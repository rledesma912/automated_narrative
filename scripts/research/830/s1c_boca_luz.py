"""S1c: la boca de la Calabaza con luz violeta adentro (como los ojos): el plano de partida para LTX.

Pinta de violeta lo oscuro entre los dientes, con un brillo suave alrededor. Solo el plano «cerca».
Uso: uv run python scripts/research/830/s1c_boca_luz.py
"""
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

AQUI = Path(__file__).parent
S = AQUI / "salidas/s0v"
OUT = AQUI / "salidas/s1c"
# la boca en plano_cerca (832 × 448): sin la nariz, el micrófono ni el cuello del saco
BOCA = [(358, 297), (436, 297), (512, 260), (514, 300), (472, 340), (400, 350), (358, 334)]
VIOLETA = (190, 95, 255)


def con_luz(im: Image.Image) -> Image.Image:
    # lo casi negro (el máximo de R, G y B): la piel en sombra sigue siendo naranja y no entra
    r, g, b = im.split()
    luma = ImageChops.lighter(ImageChops.lighter(r, g), b)
    zona = Image.new("L", im.size, 0)
    ImageDraw.Draw(zona).polygon(BOCA, fill=255)
    oscuro = luma.point(lambda v: 255 if v < 22 else (0 if v > 38 else int((38 - v) * 255 / 16)))
    hueco = ImageChops.multiply(oscuro, zona).filter(ImageFilter.GaussianBlur(1.2))
    nucleo = Image.composite(Image.new("RGB", im.size, VIOLETA), im, hueco)
    brillo = Image.composite(Image.new("RGB", im.size, VIOLETA), Image.new("RGB", im.size, 0),
                             hueco.filter(ImageFilter.GaussianBlur(10)).point(lambda v: v * 6 // 10))
    return ImageChops.screen(nucleo, brillo)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    con_luz(Image.open(S / "plano_cerca.png").convert("RGB")).save(OUT / "plano_cerca_luz.png")
    print(OUT / "plano_cerca_luz.png")
