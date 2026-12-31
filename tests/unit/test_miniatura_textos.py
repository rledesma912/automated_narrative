"""Spec-970: lo que lee la IA (la figura, la escena, la ficha y los avisos) y cómo llega al mockup y
a la foto (sin llamadas reales ni GPU)."""

import io
import json

from PIL import Image, ImageDraw

from src.application.services.miniatura import textos
from src.application.services.miniatura.arnes import Arnes
from src.application.services.miniatura.arte import arte as cargar_arte
from src.application.services.miniatura.arte import texto
from src.domain.interfaces import LLMResponse
from src.domain.thumbnail import Batch, Ficha, ImageTexts, Scene, Thumbnail, ThumbnailInput
from tests.support.fake_comfy import FakeComfy

FICHA = {
    "como": "abertura", "tapa": "tent opening", "tapa_vertical": False, "lado": "izq",
    "distancia": "cerca", "cabeza": ["deer skull", "antlers"], "mano": "clawed hand",
    "brazo": "forearm", "manos": 2, "sombra": False, "niebla": False, "libre": "",
}  # fmt: skip


class _LLM:
    """Responde según lo que se le pide (el esquema de la salida)."""

    def __init__(self, avisos=(), **ficha):
        self.llamadas: list[dict] = []
        self.ficha = FICHA | ficha
        self.avisos = list(avisos)

    async def generate(self, prompt, **kwargs):
        self.llamadas.append({"prompt": prompt, **kwargs})
        if "personaje" in kwargs["response_schema"]["properties"]:
            out = {"personaje": "A tall pale creature"}
        else:
            out = {
                "entendi": "Entra.", "miedo": "Ya está.", "accion": "It leans in.",
                "lugar": "Inside a tent.", "ficha": self.ficha, "avisos": self.avisos,
            }  # fmt: skip
        return LLMResponse(text=json.dumps(out), provider="fake", model="fake")

    def de(self, campo: str) -> list[dict]:
        return [x for x in self.llamadas if campo in x["response_schema"]["properties"]]


def _thumb(tmp_path, **datos) -> Thumbnail:
    fig = Image.new("RGB", (640, 360), (255, 255, 255))
    ImageDraw.Draw(fig).ellipse((260, 60, 380, 340), outline=(0, 0, 0), width=4)
    fig.save(tmp_path / "personaje.png")
    Image.new("RGB", (640, 360), (170, 170, 170)).save(tmp_path / "escenario.png")
    campos = {
        "figure_description": "Una criatura altísima.",
        "place_description": "Desde adentro de la carpa.",
        "figure_action": "Entra a la carpa; el lomo queda detrás de la tela.",
        "character_sketch": "personaje.png",
        "scene_sketch": "escenario.png",
    }
    return Thumbnail(story_id="s", input=ThumbnailInput(**(campos | datos)))


async def _armar(arnes: Arnes, thumb: Thumbnail) -> Batch:
    async for paso in arnes.armar(thumb, "Un campamento."):
        if isinstance(paso, Batch):
            return paso
    raise AssertionError("no entregó la tanda")


# ── la figura ─────────────────────────────────────────────────────────────────────
async def test_la_figura_sale_de_como_es_y_su_boceto(tmp_path):
    llm = _LLM()
    arnes, thumb = Arnes(FakeComfy(), tmp_path, llm=llm), _thumb(tmp_path)
    assert (await arnes.textos(thumb)).personaje == "A tall pale creature"
    (pedido,) = llm.de("personaje")
    assert pedido["prompt"] == "Una criatura altísima." and len(pedido["images"]) == 1
    # cambiar qué hace o el lugar no la rehace; cambiar cómo es, sí
    thumb.input.figure_action = "Mira desde afuera."
    thumb.input.place_description = "Otro lugar."
    await arnes.textos(thumb)
    assert len(llm.de("personaje")) == 1
    thumb.input.figure_description = "Una criatura baja."
    await arnes.textos(thumb)
    assert len(llm.de("personaje")) == 2


def test_el_boceto_se_achica_y_pierde_la_transparencia(tmp_path):
    ruta = tmp_path / "b.png"
    Image.new("RGBA", (3000, 2000), (0, 0, 0, 0)).save(ruta)
    im = Image.open(io.BytesIO(textos.boceto_para_la_ia(ruta).data))
    assert max(im.size) == textos.LADO_MAX and im.mode == "RGB"
    assert im.getpixel((5, 5)) == (255, 255, 255)


# ── la escena, la ficha y los avisos ──────────────────────────────────────────────
async def test_la_escena_lee_todo_junto_y_lo_que_ella_corrige_manda(tmp_path):
    llm = _LLM()
    arnes = Arnes(FakeComfy(), tmp_path, llm=llm)
    thumb = _thumb(tmp_path, light="atras", en_su_lugar=True)
    e = await arnes.escena(thumb, "Un campamento en el bosque.")
    assert e.entendi == "Entra." and e.ficha.como == "abertura" and e.ficha.manos == 2
    (pedido,) = llm.de("ficha")
    for t in ("Una criatura altísima.", "el lomo queda detrás", "Desde adentro de la carpa.",
              "Un campamento en el bosque.", "Desde atrás", "marcada: el personaje"):  # fmt: skip
        assert t in pedido["prompt"]
    assert len(pedido["images"]) == 2
    await arnes.escena(thumb, "Un campamento en el bosque.")
    assert len(llm.de("ficha")) == 1  # nada cambió
    thumb.input.scene_text = "Se asoma apenas."
    await arnes.escena(thumb, "Un campamento en el bosque.")
    assert "Se asoma apenas." in llm.de("ficha")[1]["prompt"]


async def test_hasta_tres_avisos_y_ninguno_vacio(tmp_path):
    avisos = [{"tipo": "manos", "texto": t} for t in ("a", " ", "b", "c", "d")]
    e = await Arnes(FakeComfy(), tmp_path, llm=_LLM(avisos)).escena(_thumb(tmp_path), "x")
    assert [a.texto for a in e.avisos] == ["a", "b", "c"]


async def test_una_ficha_que_se_contradice_se_acomoda(tmp_path):
    async def ficha(**f) -> Ficha:
        arnes = Arnes(FakeComfy(), tmp_path, llm=_LLM(**f))
        return (await arnes.escena(_thumb(tmp_path), "x")).ficha

    f = await ficha(como="detras", tapa=" ", sombra=True, manos=7, cabeza=[" "], mano="")
    assert f.como == "suelta" and not f.sombra and f.manos == 2
    assert f.cabeza == ["head"] and f.mano == "hand"
    assert (await ficha(sombra=True)).sombra is True


def test_el_personaje_entero_nunca_es_un_aviso():
    """Los bocetos van por separado a propósito: esconder al personaje es trabajo del sistema."""
    t = texto("ia_escena")
    assert "NUNCA es un aviso" in t and "Sin pedirle que redibuje" in t


# ── el pedido de la foto ──────────────────────────────────────────────────────────
_ESCENA = Scene(accion="It waits.", lugar="A forest at night.")


def test_el_pedido_de_la_foto_lleva_todo_y_la_niebla_solo_si_la_pidio():
    a, txt = cargar_arte(), ImageTexts(personaje="A creature.")
    for camino in ("dibujo", "muneco"):
        for luz in a.luces.values():
            p = textos.pedido_de_foto(txt, _ESCENA, luz.pedido, camino)
            for t in ("A creature.", "It waits.", "A forest at night.", luz.pedido, "It is night"):
                assert t in p
            assert "{" not in p and "fog" not in p and "shadow with blurred" not in p
        assert ("mannequin" in p) == (camino == "muneco")
    con = _ESCENA.model_copy(update={"ficha": Ficha(niebla=True, como="abertura", sombra=True)})
    p = textos.pedido_de_foto(txt, con, "x", "dibujo")
    assert "whitish fog" in p and "crisp dark shadow" in p


# ── del mockup a la foto ──────────────────────────────────────────────────────────
async def test_sam_busca_lo_que_nombra_la_ficha(tmp_path):
    comfy = FakeComfy()
    comfy.no_encuentra = {"thick tree in the foreground:1"}
    ficha = {"como": "detras", "tapa": "thick tree in the foreground", "tapa_vertical": True}
    thumb = _thumb(tmp_path)
    await _armar(Arnes(comfy, tmp_path, llm=_LLM(**ficha)), thumb)
    dibujos = [v["texto"] for v in comfy.valores if v.get("umbral") == 0.3]
    assert dibujos[:5] == [
        "deer skull:1", "antlers:2", "clawed hand:2", "thick tree in the foreground:1", "tree:1",
    ]  # fmt: skip
    assert thumb.mockup.hay_muneco is True


async def test_la_sombra_usa_la_luz_de_atras_y_avisa(tmp_path):
    """D10."""
    comfy, thumb = FakeComfy(), _thumb(tmp_path, light="oscuro")
    im = Image.new("RGB", (640, 360), (170, 170, 170))
    ImageDraw.Draw(im).rectangle((250, 0, 390, 300), fill=(10, 10, 10))
    im.save(tmp_path / "escenario.png")
    comfy.cosas = {"deer skull:1": (0.45, 0.1, 0.55, 0.3)}
    thumb.input.en_su_lugar = True
    arnes = Arnes(comfy, tmp_path, llm=_LLM(sombra=True))
    await _armar(arnes, thumb)
    fotos = [v for r, v in zip(comfy.llamadas, comfy.valores, strict=True) if r == "qwen_mockup"]
    assert all(cargar_arte().luz_de_tela in f["prompt"] for f in fotos)
    assert [a.tipo for a in thumb.mockup.avisos] == ["luz_de_tela"]
    thumb.input.light = "atras"  # la eligió ella: nada que avisar
    await _armar(arnes, thumb)
    assert thumb.mockup.avisos == []


async def test_una_foto_que_no_coincide_se_avisa_y_no_se_repite(tmp_path):
    """D6 y §10: repetir salvaba 1 de 12 y triplicaba la espera."""
    comfy, thumb = FakeComfy(), _thumb(tmp_path)
    comfy.dos_cabezas = 99
    tanda = await _armar(Arnes(comfy, tmp_path, llm=_LLM(como="suelta")), thumb)
    assert comfy.llamadas.count("qwen_mockup") == 4
    assert len(tanda.images) == 4 and all(i.revisar for i in tanda.images)


async def test_con_mas_intentos_prueba_otra_semilla(tmp_path):
    comfy, thumb = FakeComfy(), _thumb(tmp_path)
    arte = cargar_arte()
    arte = arte.model_copy(update={"control": arte.control.model_copy(update={"intentos": 3})})
    arnes = Arnes(comfy, tmp_path, arte=arte, llm=_LLM(como="suelta"))
    comfy.dos_cabezas = 1  # solo la primera foto
    tanda = await _armar(arnes, thumb)
    fotos = [v for r, v in zip(comfy.llamadas, comfy.valores, strict=True) if r == "qwen_mockup"]
    assert len(fotos) == 4 + 1 and fotos[1]["semilla"] == fotos[0]["semilla"] + 1000
    assert not any(i.revisar for i in tanda.images)


async def test_con_un_encuadre_elegido_salen_las_cuatro_de_ese(tmp_path):
    thumb = _thumb(tmp_path, framing="2")
    tanda = await _armar(Arnes(FakeComfy(), tmp_path, llm=_LLM(como="suelta")), thumb)
    assert [i.template for i in tanda.images] == ["cerca_1", "cerca_2", "cerca_3", "cerca_4"]


async def test_la_ia_local_deja_la_gpu_antes_de_la_foto(tmp_path):
    liberadas: list[int] = []

    async def liberar():
        liberadas.append(1)

    arnes = Arnes(FakeComfy(), tmp_path, llm=_LLM(), liberar_llm=liberar)
    async for _ in arnes.esperar_gpu():
        pass
    assert liberadas == [1]
