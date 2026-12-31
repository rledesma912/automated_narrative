"""Spec-910 P4: el banco de movimientos y la hojita de una toma."""

import copy

import pytest

from src.application.services.calabaza.banco import TARDA, USOS, Banco, banco, hojita, necesita

CLAVES = sorted(banco().movimientos)


def test_el_banco_tiene_los_aprobados_y_cubre_todos_los_usos():
    assert len(CLAVES) == 23
    assert {m.uso for m in banco().movimientos.values()} == set(USOS)
    assert "escucha" not in CLAVES  # rechazado dos veces
    nombres = [m.nombre for m in banco().movimientos.values()]
    assert len(set(nombres)) == len(nombres)


@pytest.mark.parametrize("clave", CLAVES)
@pytest.mark.parametrize("dura,palabra", [(1.6, 0.2), (3.0, 0.5), (5.0, 1.9), (6.0, 5.5)])
def test_la_hojita_arranca_en_la_pose_y_nunca_apura_un_gesto(clave, dura, palabra):
    h = hojita(clave, dura, palabra)
    m = banco().movimientos[clave]
    ind = h["indicaciones"]
    assert ind[0]["a"] == 0 and ind[0]["brazo"] == m.arranca
    assert [i["a"] for i in ind] == sorted(i["a"] for i in ind)
    assert ind[-1]["a"] <= dura + 0.3
    brazos = [i for i in ind if "brazo" in i]
    for x, y in zip(brazos, brazos[1:], strict=False):
        if x["brazo"] != y["brazo"]:
            assert y["a"] - x["a"] >= y["tarda"] - 0.03, (clave, x, y)
    assert set(h["gestos"]) == {i["brazo"] for i in brazos}


def test_el_momento_fuerte_cae_en_la_palabra():
    h = hojita("dedo", 5.0, 2.4)
    assert next(i["a"] for i in h["indicaciones"] if i.get("brazo") == "advierte") == 2.4


def test_una_palabra_muy_temprana_espera_al_gesto():
    h = hojita("dedo", 5.0, 0.1)
    a = next(i["a"] for i in h["indicaciones"] if i.get("brazo") == "advierte")
    assert a == pytest.approx(TARDA + 0.1)


def test_cuanto_necesita_cada_uno():
    m = banco().movimientos
    assert necesita(m["mirada"]) < 1  # sin brazo, entra en cualquier frase
    assert 1.3 <= necesita(m["dedo"]) <= 1.4
    assert necesita(m["despedida"]) > 3


@pytest.mark.parametrize("clave", CLAVES)
def test_una_palabra_del_final_no_corta_el_gesto(clave):
    m = banco().movimientos[clave]
    dura = necesita(m) + 0.5
    ind = hojita(clave, dura, dura - 0.1)["indicaciones"]
    pedidos = [p.brazo for p in m.pasos if p.brazo]
    hechos = [i["brazo"] for i in ind if "brazo" in i]
    assert not pedidos or hechos[-1] == pedidos[-1] or m.cierre
    assert max((i["a"] for i in ind if "brazo" in i), default=0) <= dura + 0.01


def test_el_plano_se_puede_cambiar():
    assert hojita("dedo", 4, 2)["pose"] == "quieto_cerca"
    assert hojita("dedo", 4, 2, "medio")["pose"] == "quieto_medio"


def _roto(**cambios):
    b = banco()
    m = copy.deepcopy(b.movimientos["dedo"].model_dump())
    m.update(cambios)
    return {"movimientos": {"dedo": m}, "gestos": b.gestos}


@pytest.mark.parametrize(
    "cambios",
    [
        {"uso": "bailar"},
        {"pose": "bienvenida_cerca"},  # la mano de esa foto no coincide: seis dedos
        {"pose": "senala_cerca"},
        {"pasos": [{"a": 0, "brazo": "no_existe"}]},
    ],
)
def test_un_banco_mal_escrito_no_arranca(cambios):
    with pytest.raises(ValueError, match="dedo"):
        Banco(**_roto(**cambios))
