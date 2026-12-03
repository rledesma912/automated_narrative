"""Spec-840 T0: ¿la figura quedó donde la dibujó Yael?

- `caja_del_boceto`: la caja de lo dibujado en el boceto del personaje (lo que se aparta del
  color del borde: sirve con fondo gris, blanco o de cualquier color liso).
- `caja_de_mascara`: la caja de una máscara (la del recorte de BiRefNet).
- `desvio`: cuánto se apartan dos cajas, en % del cuadro (el peor de los cuatro bordes).
- `hoja`: la imagen con el contorno del boceto encima, en rojo, para mirarla.

Uso: uv run python scripts/research/840/superponer.py <boceto> <mascara>...
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

Caja = tuple[int, int, int, int]


def color_del_borde(im: Image.Image) -> tuple[int, ...]:
    """La mediana del marco de 4 px: el fondo liso del boceto."""
    rgb = im.convert("RGB")
    w, h = rgb.size
    marco = Image.new("L", (w, h), 255)
    ImageDraw.Draw(marco).rectangle((4, 4, w - 5, h - 5), fill=0)
    return tuple(round(v) for v in ImageStat.Stat(rgb, marco).median)


def figura_del_boceto(im: Image.Image, umbral: int = 40) -> Image.Image:
    """Máscara (L) de lo dibujado: lo que se aparta del fondo en más de `umbral`."""
    rgb = im.convert("RGB")
    fondo = Image.new("RGB", rgb.size, color_del_borde(rgb))
    dif = ImageChops.difference(rgb, fondo).convert("L")
    return dif.point(lambda v: 255 if v > umbral else 0)


def caja_del_boceto(im: Image.Image, umbral: int = 40) -> Caja | None:
    return figura_del_boceto(im, umbral).getbbox()


def caja_de_mascara(m: Image.Image, tam: tuple[int, int] | None = None) -> Caja | None:
    m = m.convert("L")
    if tam and m.size != tam:
        m = m.resize(tam)
    return m.point(lambda v: 255 if v > 128 else 0).getbbox()


def desvio(caja: Caja, ref: Caja, tam: tuple[int, int]) -> float:
    """El peor borde, en % del ancho (x) o del alto (y) del cuadro."""
    w, h = tam
    return round(
        100
        * max(
            abs(caja[0] - ref[0]) / w,
            abs(caja[2] - ref[2]) / w,
            abs(caja[1] - ref[1]) / h,
            abs(caja[3] - ref[3]) / h,
        ),
        1,
    )


def hoja(im: Image.Image, boceto: Image.Image) -> Image.Image:
    """La imagen con el contorno de la figura del boceto en rojo."""
    out = im.convert("RGB")
    m = figura_del_boceto(boceto).resize(out.size)
    m = m.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))  # cierra el trazo
    borde = ImageChops.subtract(m.filter(ImageFilter.MaxFilter(5)), m)
    return Image.composite(Image.new("RGB", out.size, (255, 40, 40)), out, borde)


if __name__ == "__main__":
    boceto = Image.open(sys.argv[1])
    ref = caja_del_boceto(boceto)
    print("boceto", boceto.size, ref)
    for f in sys.argv[2:]:
        m = Image.open(f)
        c = caja_de_mascara(m, boceto.size)
        print(Path(f).name, c, "desvío", desvio(c, ref, boceto.size) if c else None, "%")
