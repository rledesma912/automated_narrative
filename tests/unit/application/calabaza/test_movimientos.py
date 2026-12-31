"""Spec-910 P4: qué movimiento va en cada frase. La IA propone y el código manda."""

import json

import pytest

from src.application.services.calabaza import movimientos
from src.application.services.calabaza.banco import banco, necesita
from src.application.services.calabaza.estado import Estado, Frase
from src.domain.exceptions import LLMUnavailableError
from src.domain.interfaces import LLMResponse

TEXTOS = [
    "Bienvenidos a la cripta.",
    "¿Quién golpea la puerta?",
    "Nadie cruza el monte.",
    "El monte.",
]


def _estado(textos=TEXTOS, dura=4.0) -> Estado:
    frases = []
    for i, t in enumerate(textos):
        dichas = [(p, 0.5 * k, 0.5 * k + 0.4) for k, p in enumerate(t.split())]
        frases.append(Frase(clave=str(i), texto=t, dura=dura, dichas=dichas))
    return Estado(frases=frases)


class IA:
    def __init__(self, *frases, error=None):
        self.frases, self.error, self.pedidos = frases, error, []

    async def generate(self, prompt, **kwargs):
        self.pedidos.append(prompt)
        if self.error:
            raise self.error
        salida = [
            dict(zip(("frase", "movimiento", "palabra"), f, strict=True)) for f in self.frases
        ]
        return LLMResponse(text=json.dumps({"frases": salida}))


def _claves(e):
    return [f.movimiento for f in e.frases]


def _valido(e, cual="intro"):
    m = _claves(e)
    assert len(set(m)) == len(m)
    for i, f in enumerate(e.frases):
        assert f.movimiento in movimientos.posibles(
            movimientos.plano_de(i, len(e.frases), cual), f.dura
        )


async def test_lo_que_propone_la_ia_y_la_palabra_donde_cae():
    e = _estado()
    ia = IA((1, "brazo_abierto", "cripta"), (2, "dedo", "golpea"), (3, "a_lo_lejos", "monte"), (4, "secreto", "monte"))  # fmt: skip
    await movimientos.elegir(e, "intro", ia)
    assert _claves(e) == ["brazo_abierto", "dedo", "a_lo_lejos", "secreto"]
    assert (e.frases[0].palabra, e.frases[0].segundo) == ("cripta", 1.5)  # sin el punto
    assert e.frases[1].segundo == 0.5


async def test_lo_que_no_va_lo_reemplaza_el_codigo():
    e = _estado()
    ia = IA((1, "bailar", ""), (2, "a_lo_lejos", "x"), (3, "a_lo_lejos", ""), (4, "charla", ""))
    await movimientos.elegir(e, "intro", ia)
    _valido(e)
    assert _claves(e)[2:] == ["a_lo_lejos", "charla"]


@pytest.mark.parametrize("ia", [None, IA(error=LLMUnavailableError("nube", "sin crédito"))])
@pytest.mark.parametrize("cual", ["intro", "outro"])
async def test_sin_ia_elige_por_el_uso(ia, cual):
    e = _estado()
    await movimientos.elegir(e, cual, ia)
    _valido(e, cual)
    usos = [banco().movimientos[k].uso for k in _claves(e)]
    assert usos[0] == ("saludar" if cual == "intro" else "contar")


async def test_sin_ia_evita_los_del_episodio_anterior():
    e = _estado()
    await movimientos.elegir(e, "intro", None)
    antes = set(_claves(e))
    otro = _estado()
    await movimientos.elegir(otro, "intro", None, evitar=antes)
    assert not antes & set(_claves(otro))


async def test_lo_elegido_no_se_toca_y_no_se_gasta_ia():
    e = _estado()
    await movimientos.elegir(e, "intro", None)
    e.frases[0].movimiento = e.frases[2].movimiento  # repetido: lo decidió Lucas
    antes, ia = _claves(e), IA()
    await movimientos.elegir(e, "intro", ia)
    assert _claves(e) == antes and ia.pedidos == []


async def test_a_la_ia_solo_se_le_ofrece_lo_que_entra():
    e = _estado(["Hola.", "Chau."], dura=1.0)
    ia = IA((1, "despedida", "Hola"))
    await movimientos.elegir(e, "intro", ia)
    for linea in (x for x in ia.pedidos[0].splitlines() if "puede llevar:" in x):
        for k in linea.split("puede llevar: ")[1].split(", "):
            assert necesita(banco().movimientos[k]) <= 1.0
    assert "{" not in ia.pedidos[0]
    assert all(f.movimiento for f in e.frases)


async def test_una_frase_muy_corta_va_sin_brazo():
    e = _estado(["Sh."], dura=0.3)
    await movimientos.elegir(e, "intro", None)
    assert _claves(e)[0] in ("mirada", "reverencia")


def test_los_planos_se_alternan_y_el_outro_termina_de_lejos():
    for cual in ("intro", "outro"):
        for total in range(1, 14):
            planos = [movimientos.plano_de(i, total, cual) for i in range(total)]
            assert all(a != b for a, b in zip(planos, planos[1:], strict=False))
            assert planos[0 if cual == "intro" else -1] == "medio"
