"""Spec-830 C1–C2: la voz por oración y el plan de tomas (Python puro, determinístico)."""

import pytest

from src.application.services.calabaza import plan, voz
from src.application.services.calabaza.config import biblioteca as leer_biblioteca
from src.application.services.calabaza.config import config, prompt
from src.application.services.calabaza.estado import Estado
from src.config import settings
from tests.support.fake_calabaza import FakeAudiogen, biblioteca

TEXTO = (
    "Bienvenidos a la cripta. Esta noche visitamos una casa de campo, escuchamos viejas advertencias "
    "y miramos de lejos un monte que nadie cruza después de la siesta, ni de día ni de noche. "
    "El problema con los caminos prohibidos es que siempre parecen más cortos. "
    "Hasta que alguien decide tomar un atajo. Les presento... El monte prohibido."
)


@pytest.fixture
def bib(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "banco_dir", str(biblioteca(tmp_path / "banco")))
    return leer_biblioteca()


async def _estado(tmp_path, texto=TEXTO, fake=None):
    fake = fake or FakeAudiogen()
    e = Estado()
    await voz.hacer(e, texto, "intro", tmp_path / "intro", config(), fake)
    return e, fake


def test_oraciones_no_corta_en_los_puntos_suspensivos():
    assert voz.oraciones("Les presento... El monte prohibido. ¿Listos? Buenas noches.") == [
        "Les presento... El monte prohibido.",
        "¿Listos?",
        "Buenas noches.",
    ]


async def test_la_voz_reusa_las_oraciones_que_no_cambiaron(tmp_path):
    e, fake = await _estado(tmp_path)
    assert len(fake.pedidos) == 5
    total = sum(o.dura for o in e.oraciones) + 0.3 * 4 + config().voz.cola_s["intro"]
    assert abs(e.voz_dura - total) < 0.01
    await voz.hacer(
        e, TEXTO.replace("Bienvenidos", "Bienvenidas"), "intro", tmp_path / "intro", config(), fake
    )
    assert fake.pedidos[5:] == ["Bienvenidas a la cripta."]
    assert voz.al_dia(e, TEXTO.replace("Bienvenidos", "Bienvenidas"))
    assert not voz.al_dia(e, TEXTO)


async def test_el_plan(tmp_path, bib):
    e, _ = await _estado(tmp_path)
    plan.planificar(e, "intro", tmp_path / "intro", config(), bib)
    tramos = e.tramos
    cfg = config()
    assert tramos[0].plano == "medio"
    assert sum(t.plano == "medio" for t in tramos) <= cfg.plan.tope_medio
    assert all(a.pose != b.pose for a, b in zip(tramos, tramos[1:], strict=False))
    assert all(t.pose in [p.pose for p in bib.poses[t.plano]] for t in tramos)
    # la oración larga (con un silencio en el medio) se partió en dos tramos
    assert len(tramos) == 6
    largo = [t for t in tramos if t.oracion == 1]
    assert len(largo) == 2 and largo[0].hasta_o == largo[1].desde_o
    # contiguos: cada tramo empieza donde termina el anterior
    for a, b in zip(tramos, tramos[1:], strict=False):
        assert abs(a.desde + a.dura - b.desde) < 0.002
    assert abs(tramos[-1].desde + tramos[-1].dura - e.voz_dura) < 0.01
    # determinístico
    antes = [(t.clave, t.plano, t.pose) for t in tramos]
    plan.planificar(e, "intro", tmp_path / "intro", cfg, bib)
    assert [(t.clave, t.plano, t.pose) for t in e.tramos] == antes


async def test_cambiar_una_oracion_conserva_las_claves_de_las_otras(tmp_path, bib):
    e, fake = await _estado(tmp_path)
    plan.planificar(e, "intro", tmp_path / "intro", config(), bib)
    antes = {t.texto: t.clave for t in e.tramos}
    await voz.hacer(
        e, TEXTO.replace("más cortos", "más cortitos"), "intro", tmp_path / "intro", config(), fake
    )
    plan.planificar(e, "intro", tmp_path / "intro", config(), bib)
    iguales = [t for t in e.tramos if antes.get(t.texto) == t.clave]
    assert (
        len(iguales) >= len(e.tramos) - 2
    )  # la que cambió (y, como mucho, la pose de la siguiente)


def test_partir_texto_en_la_puntuacion():
    assert plan.partir_texto(
        "Esta noche visitamos una casa, escuchamos viejas advertencias", 0.5
    ) == (
        "Esta noche visitamos una casa,",
        "escuchamos viejas advertencias",
    )


def test_el_prompt_va_en_positivo_y_con_su_plano():
    assert "Framed from the chest up" in prompt("cerca")
    assert "holding the microphone" in prompt("medio")
    assert "{plano}" not in prompt("medio")


def test_una_oracion_larga_se_parte_donde_la_parte_la_voz():
    """Spec-910: antes se cortaba en la puntuación más cercana y el texto no era el que se oía."""
    from src.application.services.calabaza.plan import _entre, partir_por_lo_dicho

    texto = "Conozco a algunos de ustedes: encontrarían una rama así ... y la guardarían siempre."
    dichas = [(p, 0.5 * i, 0.5 * i + 0.5) for i, p in enumerate(texto.replace("... ", "").split())]
    a, b = partir_por_lo_dicho(texto, 4.5, dichas)
    assert a == "Conozco a algunos de ustedes: encontrarían una rama así"
    assert b == "y la guardarían siempre."
    # La palabra que cae justo en el corte va en un solo pedazo.
    assert len(_entre(dichas, 0, 4.4)) + len(_entre(dichas, 4.4, 99)) == len(dichas)
    # Nunca queda una mitad vacía.
    assert all(partir_por_lo_dicho("Buenas noches.", 9.0, [("Buenas", 0, 1), ("noches", 1, 2)]))


def test_la_cortina_no_lleva_la_fecha_de_la_version():
    from src.application.services.calabaza.montaje import sin_fecha

    assert sin_fecha("El monte prohibido · 2026-11-06 20:07") == "El monte prohibido"
    assert sin_fecha("Uno · dos") == "Uno · dos"
