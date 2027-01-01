"""Spec-790 §10.7: la miniatura por la API, con un ComfyUI de mentira (sin GPU)."""

import asyncio
import io
from collections.abc import AsyncIterator

import httpx
import pytest
from PIL import Image, ImageDraw

from src.application.services.miniatura.arte import arte
from src.config import settings
from src.infrastructure.adapters.mock_llm_adapter import MockLLMAdapter
from src.infrastructure.database.connection import init_db
from src.main import app
from src.presentation import thumbnail_jobs
from tests.support.fake_comfy import FakeComfy

_PAYLOAD = {
    "title": "La torre",
    "protagonista": "Ernesto: guardabosques",
    "relator": "Primera persona en pasado. Narrador: Ernesto.",
    "escenarios": "La torre: una torre de vigilancia en el bosque",
    "sinopsis": "Un guardabosques ve algo entre los pinos.",
}


@pytest.fixture
async def client(monkeypatch, tmp_path) -> AsyncIterator[tuple[httpx.AsyncClient, FakeComfy]]:
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{tmp_path / 'th.db'}")
    monkeypatch.setattr(settings, "miniaturas_dir", str(tmp_path / "miniaturas"))
    fake = FakeComfy()
    monkeypatch.setattr(thumbnail_jobs, "comfy_client", lambda: fake)
    # La IA de los textos, de mentira: sin esto el job llamaba al Ollama real y cargaba gemma3
    # en la GPU por 30 minutos.
    monkeypatch.setattr(
        thumbnail_jobs.LLMFactory, "get_provider", staticmethod(lambda *_a, **_k: MockLLMAdapter())
    )
    await init_db()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c, fake


def _png(w=600, h=400, figura=True) -> bytes:
    im = Image.new("RGB", (w, h), (120, 120, 120))
    if figura:
        ImageDraw.Draw(im).rectangle((w * 0.4, h * 0.1, w * 0.6, h * 0.95), fill=(40, 40, 40))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


async def _story(c) -> str:
    resp = await c.post("/api/v1/stories?action=save", json=_PAYLOAD)
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["id"]


async def _wait_job(c, job_id: str) -> dict:
    for _ in range(1200):  # el arnés suma la llamada de texto (T3.3)
        job = (await c.get(f"/api/v1/jobs/{job_id}")).json()
        if job["status"] in ("done", "failed"):
            return job
        await asyncio.sleep(0.05)
    raise AssertionError("el job no terminó")


async def test_sin_bocetos_no_arma(client):
    c, _ = client
    sid = await _story(c)
    vista = (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()
    assert vista["input"]["place_description"].startswith("La torre")  # el primer lugar (Spec-710)
    vista = (
        await c.put(
            f"/api/v1/stories/{sid}/thumbnail",
            json={"place_description": "Una torre en un bosque de pinos"},
        )
    ).json()
    assert vista["tono_propuesto"] == "gris_azul"  # D25: «bosque» (Spec-820 D4)
    # Con lo cargado pero sin ninguna tanda, la lista no dice «Con miniaturas»
    assert sid not in (await c.get("/api/v1/thumbnails")).json()["story_ids"]
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_build"})
    assert resp.status_code == 422


async def test_boceto_invalido(client):
    c, _ = client
    sid = await _story(c)
    resp = await c.post(
        f"/api/v1/stories/{sid}/thumbnail/sketches/personaje",
        files={"file": ("x.png", b"no es una imagen", "image/png")},
    )
    assert resp.status_code == 422


async def test_armar_las_4_y_recolorear(client):
    c, fake = client
    sid = await _con_bocetos(c)
    url = f"/api/v1/stories/{sid}/thumbnail"
    await c.put(url, json={"place_description": "Una torre en un bosque"})
    job = await _armar(c, sid)
    assert job["status"] == "done", job
    assert sid in (await c.get("/api/v1/thumbnails")).json()["story_ids"]

    vista = (await c.get(url)).json()
    tanda = vista["batches"][-1]
    opciones = ["cuenta_1", "cuenta_2", "cerca_1", "cerca_2"]  # Spec-970 D8
    assert [i["template"] for i in tanda["images"]] == opciones
    assert not any(i["revisar"] for i in tanda["images"])
    assert vista["scene"]["entendi"] and vista["scene"]["avisos"][0]["tipo"] == "luz"
    assert vista["mockup"]["camino"] == "dibujo" and vista["mockup"]["viejo"] is False
    assert tanda["tone"] == "gris_azul" and set(tanda["luz"]) == set(opciones)
    img = await c.get(f"{url}/images/1/cuenta_1.jpg")
    assert Image.open(io.BytesIO(img.content)).size == (1280, 720)
    # la figura (Qwen, la foto y el recorte), y una foto por opción con su control (las cabezas y
    # las manos de los dos encuadres y de cada foto)
    for receta in ("boceto_a_imagen", "foto_img2img", "recortar"):
        assert fake.llamadas.count(receta) == 1
    assert fake.llamadas.count("qwen_mockup") == 4
    assert fake.llamadas.count("sam3_texto") == 2 * (2 + 4)
    assert "klein_bocetos" not in fake.llamadas
    fotos = [v for r, v in zip(fake.llamadas, fake.valores, strict=True) if r == "qwen_mockup"]
    assert arte().luces["oscuro"].pedido in fotos[0]["prompt"]
    assert vista["texts"]["personaje"] in fotos[0]["prompt"]
    assert len({f["semilla"] for f in fotos}) == 4

    # cambiar a blanco y negro recolorea sin GPU
    antes = len(fake.llamadas)
    vista = (await c.put(url, json={"color": "byn"})).json()
    assert len(fake.llamadas) == antes
    assert vista["batches"][-1]["color"] == "byn"
    im = Image.open(io.BytesIO((await c.get(f"{url}/images/1/cerca_2.jpg")).content))
    r, g, b = im.convert("RGB").getpixel((640, 360))
    assert abs(r - g) <= 2 and abs(g - b) <= 2

    # otra tanda con otra luz: se lee de nuevo, pero la figura y el mockup se reusan
    await c.put(url, json={"light": "cerca"})
    assert (await _armar(c, sid))["status"] == "done"
    assert fake.llamadas.count("boceto_a_imagen") == 1
    assert fake.llamadas.count("qwen_mockup") == 4 + 4
    ultima = [v for r, v in zip(fake.llamadas, fake.valores, strict=True) if r == "qwen_mockup"]
    assert arte().luces["cerca"].pedido in ultima[-1]["prompt"]
    assert (await c.get(url)).json()["texts"] == vista["texts"]


async def test_el_mockup_se_ve_y_se_elige_antes_de_las_fotos(client):
    """Spec-970 D7."""
    c, fake = client
    sid = await _con_bocetos(c)
    url = f"/api/v1/stories/{sid}/thumbnail"
    assert (await c.get(f"{url}/mockup/1.png")).status_code == 404
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_scene"})
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    vista = (await c.get(url)).json()
    assert vista["mockup"]["viejo"] is False and not vista["batches"]
    assert "qwen_mockup" not in fake.llamadas
    for n in (1, 2):
        png = await c.get(f"{url}/mockup/{n}.png")
        assert Image.open(io.BytesIO(png.content)).size == (1280, 720)
    assert (await c.get(f"{url}/mockup/3.png")).status_code == 422

    assert (await c.put(url, json={"framing": "2"})).json()["mockup"]["viejo"] is False
    assert (await c.put(url, json={"framing": "9"})).status_code == 422
    vista = (await c.put(url, json={"scene_text": "Mira desde la izquierda."})).json()
    assert vista["mockup"]["viejo"] is True
    # «Ver cómo queda»: conserva lo que ella corrigió
    pedir = {"kind": "thumbnail_scene", "conservar": True}
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json=pedir)
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    vista = (await c.get(url)).json()
    assert vista["mockup"]["viejo"] is False
    assert vista["input"]["scene_text"] == "Mira desde la izquierda."
    assert fake.llamadas.count("boceto_a_imagen") == 1  # la figura ya estaba

    assert (await _armar(c, sid))["status"] == "done"
    tanda = (await c.get(url)).json()["batches"][-1]
    assert {i["template"][:5] for i in tanda["images"]} == {"cerca"}
    # otro boceto: la maqueta ya no es de ese dibujo
    await c.post(f"{url}/sketches/escenario", files={"file": ("e.png", _png(figura=False), "image/png")})  # fmt: skip
    assert (await c.get(url)).json()["mockup"] is None


async def test_con_la_compu_de_las_imagenes_apagada_la_escena_se_lee_igual(client):
    c, fake = client
    sid = await _con_bocetos(c)
    fake.vram = 0
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_scene"})
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    vista = (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()
    assert vista["scene"]["entendi"] and vista["mockup"] is None


async def _con_bocetos(c) -> str:
    sid = await _story(c)
    url = f"/api/v1/stories/{sid}/thumbnail"
    for tipo in ("personaje", "escenario"):
        await c.post(
            f"{url}/sketches/{tipo}",
            files={"file": (f"{tipo}.png", _png(figura=tipo == "personaje"), "image/png")},
        )
    await c.put(url, json={"figure_description": "Una sombra."})
    return sid


async def _armar(c, sid: str) -> dict:
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_build"})
    assert resp.status_code == 202, resp.text
    return await _wait_job(c, resp.json()["job_id"])


async def test_la_escena_se_lee_se_corrige_y_manda(client):  # Spec-960 D8 y D9
    c, _ = client
    sid = await _con_bocetos(c)
    url = f"/api/v1/stories/{sid}/thumbnail"
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_scene"})
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    vista = (await c.get(url)).json()
    assert vista["scene"]["entendi"] and not vista["batches"]
    # lo que ella corrige queda, y al armar se lee de nuevo con lo suyo
    await c.put(url, json={"scene_text": "Mira desde el pasillo."})
    antes = vista["scene"]["input_hash"]
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_build"})
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    vista = (await c.get(url)).json()
    assert vista["input"]["scene_text"] == "Mira desde el pasillo."
    assert vista["scene"]["input_hash"] != antes
    # «Que la IA la lea de nuevo» suelta lo corregido
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_scene"})
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    assert (await c.get(url)).json()["input"]["scene_text"] == ""


async def test_para_editar_la_sin_color_y_la_mas_clara(client):  # Spec-960 D11
    c, fake = client
    sid = await _con_bocetos(c)
    url = f"/api/v1/stories/{sid}/thumbnail"
    pedir = {"kind": "thumbnail_light", "opcion": "cuenta_1"}
    assert (await c.post(f"/api/v1/stories/{sid}/jobs", json=pedir)).status_code == 422
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_build"})
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    img = (await c.get(url)).json()["batches"][-1]["images"][0]
    assert img["sin_color"] is True and img["clara"] is False
    assert (await c.get(f"{url}/images/1/cuenta_1/sin_color.png")).status_code == 200
    assert (await c.get(f"{url}/images/1/cuenta_1/clara.jpg")).status_code == 404
    assert (await c.get(f"{url}/images/1/cuenta_1/otra.png")).status_code == 404
    mal = {"kind": "thumbnail_light", "opcion": "../x"}
    assert (await c.post(f"/api/v1/stories/{sid}/jobs", json=mal)).status_code == 422

    fotos = fake.llamadas.count("klein_bocetos")
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json=pedir)
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    assert fake.llamadas.count("klein_bocetos") == fotos + 1
    vista = (await c.get(url)).json()
    assert vista["batches"][-1]["images"][0]["clara"] is True and len(vista["batches"]) == 1
    clara = await c.get(f"{url}/images/1/cuenta_1/clara.jpg")
    assert Image.open(io.BytesIO(clara.content)).size == (1280, 720)
    # cambiar el color la rehace, sin GPU
    await c.put(url, json={"color": "byn"})
    assert (await c.get(f"{url}/images/1/cuenta_1/clara.jpg")).content != clara.content
    assert fake.llamadas.count("klein_bocetos") == fotos + 1


async def test_avisa_si_la_compu_de_las_imagenes_esta_apagada(client):
    c, fake = client
    sid = await _story(c)
    assert (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()["comfy_disponible"] is True
    fake.vram = 0
    assert (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()["comfy_disponible"] is False


async def test_el_texto_se_pone_solo_se_cambia_y_se_mueve(client):  # Spec-850
    c, _ = client
    sid = await _story(c)
    url = f"/api/v1/stories/{sid}/thumbnail"
    assert (await c.post(f"{url}/titles")).status_code == 422  # sin tanda
    assert (await c.put(url, json={"title_text": "x" * 61})).status_code == 422
    for tipo in ("personaje", "escenario"):
        await c.post(
            f"{url}/sketches/{tipo}",
            files={"file": (f"{tipo}.png", _png(figura=tipo == "personaje"), "image/png")},
        )
    vista = (
        await c.put(url, json={"figure_description": "Una sombra.", "title_text": "No abras"})
    ).json()
    assert vista["titulo"]["palabras"] == ["No", "abras"] and vista["titulo"]["acento"] == [1]

    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_build"})
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    tanda = (await c.get(url)).json()["batches"][-1]
    assert tanda["titles"] and tanda["title_tried"] == "No abras"
    d = tanda["titles"][0]["design"]
    img = await c.get(f"{url}/images/1/titulo_{d}.jpg")
    assert img.status_code == 200
    assert Image.open(io.BytesIO(img.content)).size == (1280, 720)

    # otro color y otras palabras: se rehace en el mismo lugar
    vista = (await c.put(url, json={"title_color": "naranja", "title_accent": [0]})).json()
    t = vista["batches"][-1]["titles"][0]
    assert t["color"] == "naranja" and t["accent"] == [0]
    assert (await c.get(f"{url}/images/1/titulo_{d}.jpg")).content != img.content
    # ninguna palabra en color también se guarda
    assert (await c.put(url, json={"title_accent": []})).json()["titulo"]["acento"] == []
    # otra frase: vuelve la palabra que propone el sistema
    vista = (await c.put(url, json={"title_text": "No mires atrás"})).json()
    assert vista["titulo"]["acento"] == [2]
    vista = (await c.post(f"{url}/titles")).json()
    assert vista["batches"][-1]["title_tried"] == "No mires atrás"
    assert (await c.post(f"{url}/titles/{d}/next")).status_code in (200, 404)
    assert (await c.post(f"{url}/titles/otro/next")).status_code == 404
    # Spec-950: «Acomodar»
    t = vista["batches"][-1]["titles"][0]
    d = t["design"]
    assert t["cortes"]["1"] == [3] and vista["titulo"]["cuadro"] == [1280, 720]
    png = await c.get(f"{url}/titles/{d}/text.png", params={"renglones": "1,2", "px": 50})
    assert Image.open(io.BytesIO(png.content)).mode == "RGBA"
    for mal in ({"renglones": "1,1", "px": 50}, {"renglones": "3", "px": 5000}):
        assert (await c.get(f"{url}/titles/{d}/text.png", params=mal)).status_code == 422
    como = {"template": t["template"], "lines": [1, 2], "px": 50, "x": 300, "y": 200}
    vista = (await c.put(f"{url}/titles/{d}", json=como)).json()
    puesto = next(x for x in vista["batches"][-1]["titles"] if x["design"] == d)
    assert {k: puesto[k] for k in como} == como
    assert (await c.put(f"{url}/titles/{d}", json={**como, "px": 5000})).status_code == 422
    assert (await c.put(f"{url}/titles/otro", json=como)).status_code == 422
    # cambiar el color de la imagen conserva el texto
    vista = (await c.put(url, json={"color": "byn"})).json()
    assert vista["batches"][-1]["titles"]


async def test_la_luz_se_elige_y_una_que_no_existe_no_se_guarda(client):  # Spec-890 D4
    c, _ = client
    sid = await _story(c)
    vista = (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()
    assert vista["input"]["light"] == "oscuro" and vista["luz_efectiva"] == "oscuro"
    assert [x["id"] for x in vista["luces"]] == ["oscuro", "luna", "atras", "cerca"]
    assert all(x["nombre"] and x["ayuda"] for x in vista["luces"])
    vista = (await c.put(f"/api/v1/stories/{sid}/thumbnail", json={"light": "cerca"})).json()
    assert vista["input"]["light"] == "cerca"
    resp = await c.put(f"/api/v1/stories/{sid}/thumbnail", json={"light": "faroles"})
    assert resp.status_code == 422
    vista = (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()
    assert vista["input"]["light"] == "cerca"


def test_una_miniatura_vieja_se_lee():  # Spec-890: sin la luz y con los textos de antes
    from src.domain.thumbnail import Thumbnail

    vieja = {
        "story_id": "x",
        "input": {"figure": "entidad", "en_su_lugar": True},
        "texts": {
            "personaje": "a creature",
            "escenario": "a forest",
            "a_medio_ver": "mucho",
            "medido": "tree: left",
            "fotos": {"cuenta_1": "a photo"},
        },
    }
    t = Thumbnail.model_validate(vieja)
    assert t.input.light == "oscuro"
    assert t.texts.personaje == "a creature" and t.mockup is None
    # Spec-970: una escena de la 960, con sus tomas
    vieja["scene"] = {"entendi": "Mira.", "ambiente": "cold", "tomas": [{"nombre": "x"}]}
    assert Thumbnail.model_validate(vieja).scene.ficha.como == "suelta"
