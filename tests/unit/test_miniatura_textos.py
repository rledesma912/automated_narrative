"""Spec-790 T6.5: la IA mira los bocetos al separar las descripciones (sin llamadas reales)."""

import io
import json

import pytest
from PIL import Image

from src.application.services.miniatura import textos
from src.application.services.miniatura.arnes import Arnes
from src.application.services.miniatura.arte import arte as cargar_arte
from src.domain.interfaces import LLMResponse
from src.domain.thumbnail import Thumbnail, ThumbnailInput
from tests.support.fake_comfy import FakeComfy

_SALIDA = {
    "personaje": "A tall pale creature",
    "escenario": "Tall pines in the fog",
    "relacion": "",
    "accion": "",
    "a_medio_ver": "no",
}


class _LLM:
    def __init__(self):
        self.llamadas: list[dict] = []

    async def generate(self, prompt, **kwargs):
        self.llamadas.append({"prompt": prompt, **kwargs})
        return LLMResponse(text=json.dumps(_SALIDA), provider="fake", model="fake")


def _png(ruta, color=(200, 200, 200), size=(400, 300), modo="RGB"):
    Image.new(modo, size, color).save(ruta, "PNG")


def _thumb(tmp_path) -> Thumbnail:
    _png(tmp_path / "personaje.png", (30, 30, 30))
    _png(tmp_path / "escenario.png", (220, 220, 220))
    return Thumbnail(
        story_id="s",
        input=ThumbnailInput(
            figure_description="Una criatura altísima.",
            place_description="Un bosque de pinos.",
            character_sketch="personaje.png",
            scene_sketch="escenario.png",
        ),
    )


async def test_manda_los_dos_bocetos_primero_el_personaje(tmp_path):
    llm = _LLM()
    arnes = Arnes(FakeComfy(), tmp_path, llm=llm)
    txt = await arnes.textos(_thumb(tmp_path))
    assert txt.escenario == "Tall pines in the fog"
    imagenes = llm.llamadas[0]["images"]
    assert [i.media_type for i in imagenes] == ["image/jpeg", "image/jpeg"]
    oscuro, claro = (Image.open(io.BytesIO(i.data)).getpixel((10, 10)) for i in imagenes)
    assert sum(oscuro) < sum(claro)  # el orden: personaje, después el lugar


async def test_cambiar_un_boceto_vuelve_a_leer(tmp_path):
    llm = _LLM()
    arnes = Arnes(FakeComfy(), tmp_path, llm=llm)
    thumb = _thumb(tmp_path)
    await arnes.textos(thumb)
    await arnes.textos(thumb)
    assert len(llm.llamadas) == 1  # nada cambió: se reusa
    _png(tmp_path / "escenario.png", (100, 180, 100))
    await arnes.textos(thumb)
    assert len(llm.llamadas) == 2


async def test_cambiar_la_descripcion_vuelve_a_leer(tmp_path):
    llm = _LLM()
    arnes = Arnes(FakeComfy(), tmp_path, llm=llm)
    thumb = _thumb(tmp_path)
    await arnes.textos(thumb)
    thumb.input.place_description = "Un cementerio."
    await arnes.textos(thumb)
    assert len(llm.llamadas) == 2


def test_el_boceto_se_achica_y_pierde_la_transparencia(tmp_path):
    ruta = tmp_path / "grande.png"
    _png(ruta, (0, 0, 0, 0), size=(4000, 2000), modo="RGBA")
    img = textos.boceto_para_la_ia(ruta)
    im = Image.open(io.BytesIO(img.data))
    assert im.format == "JPEG" and max(im.size) == textos.LADO_MAX
    assert im.getpixel((5, 5)) == (255, 255, 255)  # lo transparente es papel blanco


def test_el_prompt_de_sistema_habla_de_los_bocetos():
    from src.application.services.miniatura.arte import texto

    sistema = texto("ia_sistema")
    assert "bocetos" in sistema and "primero el del personaje" in sistema


def test_el_tronco_de_escondido_esta_en_positivo_y_pide_que_asome():
    """Spec-820: lo que se suma a la foto única cuando la figura va detrás del tronco."""
    from src.application.services.miniatura.arte import texto

    p = texto("detras")
    assert "in front of" in p and "peek out" in p


async def test_la_ia_local_deja_la_gpu_antes_de_comfy(tmp_path, monkeypatch):
    """Spec-840: con gemma4 en Ollama, el modelo sale de la VRAM antes de esperar la GPU y
    después de escribir la foto de una «Parecida» (que va en seguida en ComfyUI)."""
    liberadas: list[int] = []

    async def liberar():
        liberadas.append(1)

    arnes = Arnes(FakeComfy(), tmp_path, llm=_LLM(), liberar_llm=liberar)
    async for _ in arnes.esperar_gpu():
        pass
    assert liberadas == [1]

    async def fotos(*_a, **_k):
        assert liberadas == [1]  # todavía no: la IA está escribiendo
        return {"fiel": "A real photograph"}

    monkeypatch.setattr(textos, "prompts_de_foto", fotos)
    thumb = _thumb(tmp_path)
    txt = await arnes.textos(thumb)
    assert await arnes.prompt_de_parecida(thumb, txt, tmp_path / "escenario.png") == (
        "A real photograph",
        [],
    )
    assert liberadas == [1, 1]


@pytest.mark.parametrize(
    ("descripcion", "esperado"),
    [
        ("De piel negra. Sus ojos brillan color rojo.", (True, True)),
        ("Una criatura alta y flaca", (False, True)),
        ("Con ojos amarillos que brillan", (False, False)),
        ("Con ojos rojos y un vestido rojo", (True, False)),
        ("Con ojos rojos, la boca con sangre", (True, False)),
        ("Una nena que sostiene una calabaza tallada", (False, False)),
        ("Un hombre con una vela", (False, False)),
        ("De cara redonda y ojos negros", (False, False)),
    ],
)
def test_que_se_retoca_segun_la_descripcion(descripcion, esperado):  # Spec-840 D14, D15
    i = ThumbnailInput(figure_description=descripcion)
    assert textos.retoques(i, cargar_arte()) == esperado


@pytest.mark.parametrize(
    ("caja", "esperado"),
    [
        ([650, 680, 1000, 1000], "in the right foreground"),  # la almohada de Yael
        ([287, 719, 998, 1000], "in the right foreground"),  # la cama
        ([94, 62, 357, 733], "on the left"),
        ([480, 501, 725, 845], "in the center"),
        ([504, 38, 398, 332], "in the center"),
    ],
)
def test_la_posicion_sale_de_la_caja(caja, esperado):  # Spec-840 D18
    assert textos.posicion(caja, cargar_arte()) == esperado


def test_el_lugar_usa_la_lista_medida_y_lo_que_se_ve_lejos():  # Spec-840 D18
    ia = "A painting above the dresser. Through the window, a wooded countryside."
    out = textos.escenario_medido("- bed: in the right foreground\n- window: on the left", ia)
    assert out == (
        "Bed in the right foreground; window on the left. Through the window, a wooded countryside."
    )
    assert textos.escenario_medido("", ia) == ia


def test_todo_prompt_de_foto_es_de_noche_y_con_niebla():  # Spec-860 C1
    for interior in (True, False):
        p = textos.de_noche("A creature.", interior, False)
        assert "dead of night" in p and "fog" in p and "A creature." in p
    assert ("room" in textos.de_noche("x", True, False)) and "pumpkin" in textos.de_noche(
        "x", False, True
    )


def test_un_prompt_de_dia_no_pasa():  # Spec-860 C3
    a = cargar_arte()
    assert textos.se_dibujan("A house on an overcast day", "un día soleado", a) == ["overcast day"]


def test_la_ventana_es_la_mas_grande_y_no_una_cortina():  # Spec-860 D6
    a = cargar_arte()
    cosas = [
        textos._Cosa(cosa="Window curtains", caja=[0, 0, 900, 900]),
        textos._Cosa(cosa="small window", caja=[0, 0, 50, 50]),
        textos._Cosa(cosa="Window", caja=[70, 0, 300, 1200]),
    ]
    assert textos.ventana_de(cosas, a) == [70, 0, 300, 1000]
    assert textos.ventana_de(cosas[:1], a) == []


def test_la_noche_no_nombra_cosas_que_se_dibujan():  # Spec-860: Peter salió con casas en el bosque
    for interior in (True, False):
        fijo = textos.de_noche("", interior, False).lower()
        for cosa in ("building", "house", "window", "mansion", "tree", "moon"):
            assert cosa not in fijo
