"""Spec-890: lo que escribe la IA para la miniatura y lo que tapa a la figura (sin llamadas reales
ni GPU)."""

import io
import json

from PIL import Image, ImageDraw

from src.application.services.miniatura import textos
from src.application.services.miniatura.arnes import Arnes
from src.application.services.miniatura.arte import arte as cargar_arte
from src.domain.interfaces import LLMResponse
from src.domain.thumbnail import ImageTexts, Thumbnail, ThumbnailInput
from tests.support.fake_comfy import FakeComfy


class _LLM:
    """Responde según lo que se le pide (el esquema de la salida). `votos`: lo que elige en cada
    vuelta."""

    def __init__(self, cosas=("tent wall", "open tent entrance"), votos=([1], [1], [])):
        self.llamadas: list[dict] = []
        self.cosas = list(cosas)
        self.votos = list(votos)

    async def generate(self, prompt, **kwargs):
        self.llamadas.append({"prompt": prompt, **kwargs})
        campos = set(kwargs["response_schema"]["properties"])
        if campos == {"personaje", "accion"}:
            out = {"personaje": "A tall pale creature", "accion": "It leans in through the gap."}
        elif campos == {"lugar"}:
            out = {"lugar": "Seen from inside a tent, looking out at a pine forest."}
        elif "toma_1" in campos:
            t = {"nombre": "Desde abajo", "pedido": "Seen from the floor."}
            out = {"entendi": "Entra.", "miedo": "Ya está.", "ambiente": "Cold."}
            out |= {"toma_1": t, "toma_2": t}
        elif campos == {"cosas"}:
            out = {"cosas": self.cosas}
        else:
            out = {"tapan": self.votos.pop(0)}
        return LLMResponse(text=json.dumps(out), provider="fake", model="fake")

    def de(self, campo: str) -> list[dict]:
        return [x for x in self.llamadas if campo in x["response_schema"]["properties"]]


def _png(ruta, color=(200, 200, 200), size=(400, 300)):
    Image.new("RGB", size, color).save(ruta, "PNG")


def _thumb(tmp_path, **datos) -> Thumbnail:
    fig = Image.new("RGB", (640, 360), (255, 255, 255))
    ImageDraw.Draw(fig).ellipse((260, 60, 380, 340), outline=(0, 0, 0), width=4)
    fig.save(tmp_path / "personaje.png")
    _png(tmp_path / "escenario.png", (220, 220, 220), (640, 360))
    return Thumbnail(
        story_id="s",
        input=ThumbnailInput(
            figure_description="Una criatura altísima.",
            place_description="Desde adentro de la carpa.",
            figure_action="Entra a la carpa; el lomo queda detrás de la tela.",
            character_sketch="personaje.png",
            scene_sketch="escenario.png",
            **datos,
        ),
    )


# ── los textos ────────────────────────────────────────────────────────────────────
async def test_la_figura_mira_los_dos_bocetos_y_el_lugar_el_suyo(tmp_path):
    llm = _LLM()
    txt = await Arnes(FakeComfy(), tmp_path, llm=llm).textos(_thumb(tmp_path))
    assert txt.personaje == "A tall pale creature"
    assert txt.accion == "It leans in through the gap."
    assert txt.lugar.startswith("Seen from inside a tent")
    (figura,) = llm.de("personaje")
    oscuro, claro = (Image.open(io.BytesIO(i.data)).getpixel((320, 200)) for i in figura["images"])
    assert sum(oscuro) > sum(claro)  # primero el personaje (papel blanco), después el lugar
    (lugar,) = llm.de("lugar")
    assert len(lugar["images"]) == 1 and "Desde adentro de la carpa." in lugar["prompt"]


async def test_se_reusan_hasta_que_cambia_un_boceto_o_un_texto(tmp_path):
    llm = _LLM()
    arnes = Arnes(FakeComfy(), tmp_path, llm=llm)
    thumb = _thumb(tmp_path)
    await arnes.textos(thumb)
    await arnes.textos(thumb)
    assert len(llm.de("personaje")) == 1  # nada cambió
    _png(tmp_path / "escenario.png", (100, 180, 100))
    await arnes.textos(thumb)
    thumb.input.figure_action = "Mira desde afuera."
    await arnes.textos(thumb)
    assert len(llm.de("personaje")) == 3


async def test_sin_ia_van_sus_textos_tal_cual(tmp_path):
    txt = await Arnes(FakeComfy(), tmp_path).textos(_thumb(tmp_path))
    assert txt.personaje == "Una criatura altísima." and txt.lugar == "Desde adentro de la carpa."


def test_el_boceto_se_achica_y_pierde_la_transparencia(tmp_path):
    ruta = tmp_path / "b.png"
    Image.new("RGBA", (3000, 2000), (0, 0, 0, 0)).save(ruta)
    im = Image.open(io.BytesIO(textos.boceto_para_la_ia(ruta).data))
    assert max(im.size) == textos.LADO_MAX and im.mode == "RGB"
    assert im.getpixel((5, 5)) == (255, 255, 255)


def test_los_prompts_de_la_ia_no_hablan_de_niebla_ni_de_luz():
    """Spec-890: la niebla se fue (A) y la luz la elige la autora (D4)."""
    from src.application.services.miniatura.arte import texto

    for paso in ("ia_sistema", "ia_lugar", "ia_nombrar", "ia_elegir_tapa"):
        t = texto(paso).lower()
        assert "niebla en capas" not in t and "fog" not in t, paso
    assert "luz" in texto("ia_lugar").lower()  # dice que no hable de la luz


def test_el_pedido_de_la_foto_lleva_la_luz_que_eligio():
    a = cargar_arte()
    txt = ImageTexts(personaje="A creature.", accion="It waits.", lugar="A forest at night.")
    p = textos.pedido_de_foto(txt, a.luces["cerca"].pedido)
    assert "A forest at night." in p and "It waits." in p and "The figure: A creature." in p
    assert a.luces["cerca"].pedido in p
    assert "{" not in p and "fog" not in p.lower()


# ── la escena (Spec-960) ──────────────────────────────────────────────────────────
async def test_la_escena_lee_todo_junto_y_lo_que_ella_corrige_manda(tmp_path):
    llm = _LLM()
    arnes = Arnes(FakeComfy(), tmp_path, llm=llm)
    thumb = _thumb(tmp_path, light="atras")
    e = await arnes.escena(thumb, "Un campamento en el bosque.")
    assert e.entendi == "Entra." and [t.nombre for t in e.tomas] == ["Desde abajo"] * 2
    (pedido,) = llm.de("toma_1")
    for t in ("Una criatura altísima.", "el lomo queda detrás", "Desde adentro de la carpa.",
              "Un campamento en el bosque.", "Desde atrás"):  # fmt: skip
        assert t in pedido["prompt"]
    assert len(pedido["images"]) == 2
    await arnes.escena(thumb, "Un campamento en el bosque.")
    assert len(llm.de("toma_1")) == 1  # nada cambió
    thumb.input.scene_text = "Se asoma apenas."
    await arnes.escena(thumb, "Un campamento en el bosque.")
    assert "Se asoma apenas." in llm.de("toma_1")[1]["prompt"]


async def test_sin_ia_no_hay_escena(tmp_path):
    e = await Arnes(FakeComfy(), tmp_path).escena(_thumb(tmp_path), "x")
    assert e.tomas == [] and e.ambiente == ""


def test_todas_las_fotos_son_de_noche_y_con_la_luz_de_relleno():
    txt = ImageTexts(personaje="A creature.", accion="It waits.", lugar="A forest.")
    for luz in cargar_arte().luces.values():
        for p in (
            textos.pedido_de_foto(txt, luz.pedido, "Cold air."),
            textos.pedido_de_toma(txt, luz.pedido, "Cold air.", "Seen from the floor."),
        ):
            assert "It is night and the sky is black." in p and "hidden fill light" in p
            assert luz.pedido in p and "Cold air." in p and "{" not in p


# ── lo que tapa (P1, ronda 4) ─────────────────────────────────────────────────────
async def test_lo_que_tapa_es_lo_que_elige_la_mayoria(tmp_path):
    comfy = FakeComfy()
    comfy.cosas = {"tent wall": (0.6, 0, 1, 1), "open tent entrance": (0, 0, 0.4, 1)}
    llm = _LLM(votos=([1], [1, 2], []))
    arnes = Arnes(comfy, tmp_path, llm=llm)
    thumb = _thumb(tmp_path)
    txt = await arnes.textos(thumb)
    delante = await arnes.lo_que_tapa(thumb, txt)
    assert txt.cosas == ["tent wall", "open tent entrance"] and txt.tapan == [1]
    assert delante.getpixel((1100, 300)) == 255 and delante.getpixel((200, 300)) == 0
    assert [v["texto"] for v in comfy.valores] == ["tent wall", "open tent entrance"]
    elegir = llm.de("tapan")
    assert len(elegir) == 3  # tres vueltas
    assert "1: tent wall; 2: open tent entrance" in elegir[0]["prompt"]
    assert "el lomo queda detrás de la tela" in elegir[0]["prompt"]  # «Qué está haciendo»
    assert len(elegir[0]["images"]) == 2  # la lámina numerada y sus bocetos juntos


async def test_lo_que_sam_no_encuentra_no_se_numera(tmp_path):
    comfy = FakeComfy()
    comfy.no_encuentra = {"ghost"}
    llm = _LLM(cosas=("ghost", "tree trunk", "Tree trunk"), votos=([1], [1], [1]))
    arnes = Arnes(comfy, tmp_path, llm=llm)
    thumb = _thumb(tmp_path)
    txt = await arnes.textos(thumb)
    await arnes.lo_que_tapa(thumb, txt)
    assert [v["texto"] for v in comfy.valores] == ["ghost", "tree trunk"]  # sin repetidos
    assert txt.cosas == ["tree trunk"] and txt.tapan == [1]


async def test_lo_que_tapa_se_reusa_y_sin_ia_nada_tapa(tmp_path):
    llm = _LLM(votos=([1], [1], [1]))
    comfy = FakeComfy()
    arnes = Arnes(comfy, tmp_path, llm=llm)
    thumb = _thumb(tmp_path)
    txt = await arnes.textos(thumb)
    await arnes.lo_que_tapa(thumb, txt)
    antes = len(comfy.llamadas)
    await arnes.lo_que_tapa(thumb, txt)
    assert len(comfy.llamadas) == antes and len(llm.de("tapan")) == 3
    assert await Arnes(FakeComfy(), tmp_path).lo_que_tapa(thumb, txt) is None


async def test_la_ia_local_deja_la_gpu_antes_de_la_foto(tmp_path):
    """Con la IA en Ollama, el modelo sale de la VRAM antes de esperar la GPU y después de elegir
    lo que tapa (la foto va en seguida en ComfyUI)."""
    liberadas: list[int] = []

    async def liberar():
        liberadas.append(1)

    arnes = Arnes(FakeComfy(), tmp_path, llm=_LLM(), liberar_llm=liberar)
    async for _ in arnes.esperar_gpu():
        pass
    assert liberadas == [1]
    thumb = _thumb(tmp_path)
    await arnes.lo_que_tapa(thumb, await arnes.textos(thumb))
    assert liberadas == [1, 1]
