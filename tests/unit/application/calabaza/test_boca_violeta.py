"""Spec-910: la boca que se enciende por dentro, aunque sea un rato, no pasa."""

import subprocess

import pytest
from PIL import Image, ImageDraw

from src.application.services.calabaza.config import config
from src.application.services.calabaza.tomas import violeta


@pytest.mark.parametrize(("encendidos", "pasa"), [(0, True), (3, False), (24, False)])
def test_alcanza_con_un_rato_encendida(tmp_path, encendidos, pasa):
    for i in range(24):
        im = Image.new("RGB", (832, 448), (20, 15, 12))
        d = ImageDraw.Draw(im)
        # El fondo con velas también tira a naranja: no es la cabeza (Spec-920).
        d.rectangle((560, 120, 832, 330), fill=(150, 110, 60))
        d.ellipse((330, 60, 530, 230), fill=(95, 45, 15))  # la mandíbula, en sombra
        d.ellipse((330, 20, 530, 180), fill=(215, 95, 25))
        d.ellipse((370, 90, 395, 105), fill=(180, 60, 255))  # los ojos sí brillan
        boca = (190, 60, 235) if 8 <= i < 8 + encendidos else (10, 5, 5)
        d.rectangle((390, 170, 470, 190), fill=boca)
        im.save(tmp_path / f"{i:03d}.png")
    toma = tmp_path / "t.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-framerate", "24", "-i", str(tmp_path / "%03d.png"),
         "-pix_fmt", "yuv420p", str(toma)],
        check=True,
    )  # fmt: skip
    assert (violeta(toma) <= config().banco.violeta_max) is pasa
