"""Spec-900 T1.1: en qué anda un intro o un outro y qué paso sigue."""

from src.application.services.calabaza.estado import Armado, Estado, Toma, TomasDeTramo, Tramo
from src.application.services.calabaza.situacion import situacion

TEXTO = "Bienvenidos a la cripta. Pasen."


def _toma(semilla: int, sirve: bool = True) -> Toma:
    return Toma(semilla=semilla, archivo="a.mp4", ver="v.mp4", escala=1.0, sirve=sirve)


def _estado(tomas: list[int], elegidas: list[int | None], probadas: int = 2) -> Estado:
    """Un estado con voz y un tramo por ítem: cuántas tomas tiene y cuál se eligió."""
    e = Estado(texto=TEXTO, voz="voz.wav", voz_hash="h")
    for n, (cuantas, elegida) in enumerate(zip(tomas, elegidas, strict=True), start=1):
        e.tramos.append(
            Tramo(
                n=n,
                oracion=n,
                desde_o=0,
                hasta_o=2,
                desde=0,
                dura=2,
                texto="x",
                plano="medio",
                pose="quieto",
                clave=f"k{n}",
            )
        )
        e.tomas[f"k{n}"] = TomasDeTramo(
            tomas=[_toma(s) for s in range(1, cuantas + 1)], elegida=elegida, probadas=probadas
        )
    return e


def _ver(e: Estado, texto: str = TEXTO) -> tuple[str, int, int]:
    s = situacion(e, texto, "El monte", por_tramo=2, intentos=4)
    return s.clave, s.paso, s.faltan


def _armar(e: Estado) -> Estado:
    e.armado = Armado(
        firma=e.firma("El monte"), mp4="a.mp4", zip="a.zip", segundos=9, hecho="2026-12-30"
    )
    return e


def test_sin_texto():
    assert _ver(Estado(), "  ") == ("sin_texto", 1, 0)


def test_sin_empezar():
    assert _ver(Estado()) == ("sin_empezar", 1, 0)


def test_con_la_voz_y_sin_tomas_sigue_en_la_voz():
    assert _ver(Estado(texto=TEXTO, voz="voz.wav")) == ("faltan_tomas", 2, 0)
    assert _ver(_estado([0, 0], [None, None], probadas=0)) == ("faltan_tomas", 2, 0)


def test_las_tomas_cortadas_por_la_mitad():
    assert _ver(_estado([2, 0], [1, None])) == ("faltan_tomas", 3, 0)
    assert _ver(_estado([2, 1], [1, 1])) == ("faltan_tomas", 3, 0)


def test_no_faltan_tomas_si_ya_se_probaron_todas_las_semillas():
    assert _ver(_estado([2, 1], [1, 1], probadas=4)) == ("para_armar", 4, 0)


def test_falta_elegir():
    assert _ver(_estado([2, 2, 2], [1, None, None])) == ("falta_elegir", 3, 2)


def test_para_armar_y_listo():
    e = _estado([2, 2], [1, 2])
    assert _ver(e) == ("para_armar", 4, 0)
    assert _ver(_armar(e)) == ("listo", 4, 0)


def test_armado_y_despues_cambio_una_eleccion():
    e = _armar(_estado([2, 2], [1, 2]))
    e.tomas["k1"].elegida = 2
    assert _ver(e) == ("cambio", 4, 0)


def test_armado_y_despues_cambio_el_texto():
    assert _ver(_armar(_estado([2], [1])), "Otra cosa.") == ("cambio", 1, 0)
