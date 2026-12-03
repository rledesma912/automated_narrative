"""Spec-840 T0: que los números de `superponer.py` sean confiables (imágenes sintéticas)."""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
from superponer import caja_de_mascara, caja_del_boceto, desvio, hoja  # noqa: E402


def _boceto(fondo, caja):
    im = Image.new("RGB", (1280, 720), fondo)
    ImageDraw.Draw(im).rectangle(caja, fill=(0, 0, 0))
    return im


def test_caja_con_fondo_gris_y_blanco():
    for fondo in [(96, 96, 96), (255, 255, 255)]:
        assert caja_del_boceto(_boceto(fondo, (186, 139, 520, 702))) == (186, 139, 521, 703)


def test_ojos_rojos_cuentan_como_figura():
    im = _boceto((96, 96, 96), (200, 200, 300, 400))
    ImageDraw.Draw(im).rectangle((400, 100, 405, 105), fill=(255, 0, 0))
    assert caja_del_boceto(im) == (200, 100, 406, 401)


def test_mascara_escalada_al_cuadro():
    m = Image.new("L", (1344, 768), 0)
    ImageDraw.Draw(m).rectangle((0, 0, 671, 383), fill=255)
    assert caja_de_mascara(m, (1280, 720)) == (0, 0, 640, 360)


def test_desvio_el_peor_borde():
    assert desvio((0, 0, 100, 100), (0, 0, 100, 100), (1280, 720)) == 0
    assert desvio((64, 0, 100, 100), (0, 0, 100, 100), (1280, 720)) == 5.0
    assert desvio((0, 0, 100, 136), (0, 0, 100, 100), (1280, 720)) == 5.0


def test_hoja_dibuja_el_contorno_en_rojo():
    out = hoja(
        Image.new("RGB", (1280, 720), (0, 0, 0)), _boceto((96, 96, 96), (100, 100, 300, 300))
    )
    assert out.getpixel((101, 200))[0] > 200 or out.getpixel((98, 200))[0] > 200
    assert out.getpixel((200, 200)) == (0, 0, 0)
