"""Spec-790 §10.7: la miniatura por la API, con un ComfyUI de mentira (sin GPU)."""

import asyncio
import io
from collections.abc import AsyncIterator

import httpx
import pytest
from PIL import Image, ImageDraw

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
    sid = await _story(c)
    for tipo in ("personaje", "escenario"):
        resp = await c.post(
            f"/api/v1/stories/{sid}/thumbnail/sketches/{tipo}",
            files={"file": (f"{tipo}.png", _png(figura=tipo == "personaje"), "image/png")},
        )
        assert resp.status_code == 200, resp.text
    resp = await c.put(
        f"/api/v1/stories/{sid}/thumbnail",
        json={
            "figure_description": "Una criatura altísima.",
            "place_description": "Una torre en un bosque",
        },
    )
    assert resp.status_code == 200

    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_build"})
    assert resp.status_code == 202, resp.text
    job = await _wait_job(c, resp.json()["job_id"])
    assert job["status"] == "done", job

    vista = (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()
    tanda = vista["batches"][-1]
    assert [i["template"] for i in tanda["images"]] == [
        "A_der",
        "A_izq",
        "C_primer_plano",
        "B_lugar",
    ]
    assert tanda["tone"] == "gris_azul"
    img = await c.get(f"/api/v1/stories/{sid}/thumbnail/images/1/A_der.jpg")
    assert img.status_code == 200
    assert Image.open(io.BytesIO(img.content)).size == (1280, 720)
    # D15: una llamada por pieza; Spec-820: una foto única y un recorte por opción, sin fundido
    assert fake.llamadas.count("boceto_a_imagen") == 2
    assert fake.llamadas.count("foto_img2img") == 1  # el personaje (E11)
    assert fake.llamadas.count("foto_controlnet") == 1 + 4  # el escenario (T6.6) + las 4 fotos
    assert fake.llamadas.count("recortar") == 2 + 4  # las piezas + la figura en cada foto
    # T3.3: la IA separó las descripciones; S2: escribió un prompt por plantilla
    textos = (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()["texts"]
    assert textos["personaje"] and textos["escenario"] and textos["input_hash"]
    assert set(textos["fotos"]) == {"A_der", "A_izq", "C_primer_plano", "B_lugar"}
    assert all(textos["fotos"].values()) and textos["fotos_hash"]
    assert set(tanda["luz"]) == set(textos["fotos"])  # la luz de cada opción, registrada

    # cambiar a blanco y negro recolorea sin GPU
    antes = len(fake.llamadas)
    vista = (await c.put(f"/api/v1/stories/{sid}/thumbnail", json={"color": "byn"})).json()
    assert len(fake.llamadas) == antes
    assert vista["batches"][-1]["color"] == "byn"
    im = Image.open(
        io.BytesIO((await c.get(f"/api/v1/stories/{sid}/thumbnail/images/1/B_lugar.jpg")).content)
    )
    r, g, b = im.convert("RGB").getpixel((640, 360))
    assert abs(r - g) <= 2 and abs(g - b) <= 2

    # otra tanda reusa el personaje y el escenario (no cambió nada)
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_build"})
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    assert fake.llamadas.count("boceto_a_imagen") == 2  # reusa las dos piezas
    assert fake.llamadas.count("foto_img2img") == 1
    assert fake.llamadas.count("foto_controlnet") == 1 + 4 + 4  # solo las 4 fotos nuevas
    assert (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()["texts"] == textos


async def test_con_la_casilla_arma_su_composicion_y_dos_parecidas(client):
    """Spec-840: «Lo dibujé en el lugar donde va» → las 4 composiciones: dos fieles (sin
    ubicar ni espejar, la guía son sus bocetos) y dos «Parecida» (Qwen reimagina la escena y
    sigue el mismo camino: foto del personaje, prompt de la IA, foto guiada)."""
    c, fake = client
    sid = await _story(c)
    for tipo in ("personaje", "escenario"):
        resp = await c.post(
            f"/api/v1/stories/{sid}/thumbnail/sketches/{tipo}",
            files={"file": (f"{tipo}.png", _png(figura=tipo == "personaje"), "image/png")},
        )
        assert resp.status_code == 200, resp.text
    vista = (
        await c.put(
            f"/api/v1/stories/{sid}/thumbnail",
            json={
                "figure_description": "Una criatura flaca con cuernos.",
                "place_description": "Una habitación con una ventana",
                "figure_action": "Está entrando por la ventana.",
                "en_su_lugar": True,
            },
        )
    ).json()
    assert vista["input"]["en_su_lugar"] is True
    assert vista["input"]["figure_action"] == "Está entrando por la ventana."
    nombres = {p["id"]: p["nombre"] for p in vista["plantillas"]}
    assert nombres["fiel"] == "Como la dibujaste" and "A_der" in nombres

    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_build"})
    assert resp.status_code == 202, resp.text
    job = await _wait_job(c, resp.json()["job_id"])
    assert job["status"] == "done", job

    vista = (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()
    tanda = vista["batches"][-1]
    assert [i["template"] for i in tanda["images"]] == [
        "fiel",
        "fiel_foto",
        "parecida_angulo",
        "parecida_pose",
    ]
    img = await c.get(f"/api/v1/stories/{sid}/thumbnail/images/1/parecida_pose.jpg")
    assert img.status_code == 200
    assert Image.open(io.BytesIO(img.content)).size == (1280, 720)
    assert (await c.get(f"/api/v1/stories/{sid}/thumbnail/images/1/otra.jpg")).status_code == 404
    # las piezas como siempre; por «Parecida»: Qwen, la escena recortada, la criatura
    # fotografiada y recortada; las 4 fotos guiadas y la figura de cada una
    assert fake.llamadas.count("reimaginar_escena") == 2
    assert fake.llamadas.count("boceto_a_imagen") == 2
    assert fake.llamadas.count("foto_img2img") == 1 + 2
    assert fake.llamadas.count("foto_controlnet") == 1 + 4
    assert fake.llamadas.count("recortar") == 2 + 2 * 2 + 4
    textos = vista["texts"]
    assert set(textos["fotos"]) == {"fiel", "fiel_foto", "reimaginar_angulo", "reimaginar_pose"}
    assert "accion" in textos

    # sin la casilla vuelven las plantillas
    await c.put(f"/api/v1/stories/{sid}/thumbnail", json={"en_su_lugar": False})
    resp = await c.post(f"/api/v1/stories/{sid}/jobs", json={"kind": "thumbnail_build"})
    assert (await _wait_job(c, resp.json()["job_id"]))["status"] == "done"
    tanda = (await c.get(f"/api/v1/stories/{sid}/thumbnail")).json()["batches"][-1]
    assert [i["template"] for i in tanda["images"]][0] == "A_der"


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
    # cambiar el color de la imagen conserva el texto
    vista = (await c.put(url, json={"color": "byn"})).json()
    assert vista["batches"][-1]["titles"]
