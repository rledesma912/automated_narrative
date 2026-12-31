"""Spec-910 P4: el brazo del muñeco (se mueve como un brazo) y lo que acepta su servicio."""

import base64
import json
import math

import pytest

from muneco import brazo, servidor
from src.application.services.calabaza.banco import banco, hojita

FPS = 24
HOMBRO = (2.03, 0.25, -1.78)


def _punto(px, py, y=0.0):
    cam = (-0.01, -12.0, -0.8)
    plano = ((px - 417) / 100, 0.0, (144 - py) / 100)
    k = (y + 12.0) / 12.0
    return [c + (p - c) * k for c, p in zip(cam, plano, strict=True)]


def _numeros(g):
    return [
        *_punto(*g["muneca"]), *_punto(*g["codo"]), *g["dedos"], *g["pulgar_a"], *g["cierra"],
        g["separa"], *g["pulgar"],
    ]  # fmt: skip


ARTICULADOS = [k for k, m in banco().movimientos.items() if m.articula]


@pytest.mark.parametrize("clave", ARTICULADOS)
def test_el_brazo_se_mueve_como_un_brazo(clave):
    h = hojita(clave, 5.0, 1.9)
    gestos = [(i["a"], i["brazo"], i.get("tarda", 1.25)) for i in h["indicaciones"] if "brazo" in i]
    r = brazo.recorrido(HOMBRO, lambda g: _numeros(h["gestos"][g]), gestos, [0.0] * 120, 120, FPS)
    for v in r:  # el antebrazo no se estira y la mano no se deforma
        assert math.dist(v[0:3], v[3:6]) == pytest.approx(brazo.ANTEBRAZO, abs=1e-6)
        assert brazo.largo(v[6:9]) == pytest.approx(1, abs=1e-6)
        assert abs(brazo.punto(v[6:9], v[9:12])) < 1e-6
    for a, b in zip(r, r[1:], strict=False):  # ni salta ni se da vuelta de golpe
        assert math.dist(a[0:3], b[0:3]) < 0.45
        giro = math.degrees(math.acos(brazo.corta(brazo.punto(a[9:12], b[9:12]), -1, 1)))
        assert giro < 24, clave


def test_la_muneca_respeta_sus_limites():
    for g in banco().gestos["articulado"].values():
        p = brazo.preparar(HOMBRO, _numeros(g))
        for x, (a, b) in zip(p["ang"], brazo.LIMITES, strict=True):
            assert a <= x <= b


def _pedido(**cambios):
    h = json.loads(json.dumps(hojita("dedo", 3.0, 1.5)))
    p = {"hojita": h, "voz": base64.b64encode(b"RIFF....").decode(), "cuadros": 73}
    p["hojita"].update(cambios.pop("hojita", {}))
    return p | cambios


def test_un_pedido_bueno_pasa_limpio():
    h, voz, cuadros = servidor.revisar(_pedido(hojita={"salida": "/etc", "voz": "/etc/passwd"}))
    assert set(h) == {"dura", "pose", "indicaciones", "gestos", "articula"}
    assert voz[:4] == b"RIFF" and cuadros == 73


@pytest.mark.parametrize(
    "cambios",
    [
        {"hojita": {"dura": 0}},
        {"hojita": {"dura": 90}},
        {"hojita": {"pose": "quieto_lejos"}},
        {"hojita": {"gestos": {}}},
        {"hojita": {"indicaciones": []}},
        {"voz": base64.b64encode(b"no es un wav").decode()},
        {"cuadros": 5000},
    ],
)
def test_un_pedido_malo_se_rechaza(cambios):
    with pytest.raises(servidor.PedidoError):
        servidor.revisar(_pedido(**cambios))
