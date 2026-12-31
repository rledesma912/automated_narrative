"""Spec-890: los dibujos de la autora, antes de la foto (Python puro).

La composición le llega al modelo en píxeles: sus dos bocetos juntos, sin las partes de la figura
que, según lo que escribió, quedan tapadas. Python no decide qué tapa (lo elige la IA) ni pinta
nada: solo junta y recorta sus dibujos.
"""

from __future__ import annotations

from collections import Counter

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arte import Arte, Plantilla

# Los colores de la lámina que mira la IA (uno por cosa, se repiten si hay más)
TINTES = [
    (230, 80, 80),
    (80, 160, 240),
    (250, 200, 60),
    (90, 200, 120),
    (200, 110, 230),
    (250, 140, 40),
    (60, 210, 210),
    (240, 120, 180),
    (150, 150, 255),
    (180, 220, 90),
]


def silueta(boceto: Image.Image, tam: tuple[int, int], tolerancia: int = 18) -> Image.Image:
    """La figura del boceto (L, 255 = figura) en cualquier papel, blanco o gris: el fondo es lo que
    se llega desde los bordes con el color del papel; lo demás (el trazo y lo que encierra) es la
    figura. Un hueco chico en el trazo se cierra."""
    g = boceto.convert("L").resize(tam)
    w, h = tam
    bordes = [
        (0, 0),
        (w - 1, 0),
        (0, h - 1),
        (w - 1, h - 1),
        (w // 2, 0),
        (0, h // 2),
        (w - 1, h // 2),
    ]
    papel = sorted(g.getpixel(p) for p in bordes)[len(bordes) // 2]
    trazo = g.point(lambda v: 255 if abs(v - papel) > tolerancia else 0).filter(
        ImageFilter.MaxFilter(5)
    )
    fondo = trazo.copy()
    for xy in bordes:
        if fondo.getpixel(xy) == 0:
            ImageDraw.floodfill(fondo, xy, 128)
    lleno = fondo.point(lambda v: 0 if v == 128 else 255)
    return lleno.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1))


def figura(
    boceto_figura: Image.Image, plantilla: Plantilla | None, arte: Arte
) -> tuple[Image.Image, Image.Image]:
    """La figura en el cuadro (RGB) y su silueta (L). Con la casilla (`plantilla` None), donde la
    dibujó; sin la casilla, recortada por su silueta y ubicada según la plantilla (Spec-890 P3)."""
    tam = (arte.lienzo.ancho, arte.lienzo.alto)
    rgb = boceto_figura.convert("RGB").resize(tam)
    sil = silueta(boceto_figura, tam)
    if plantilla is None:
        return rgb, sil
    rgba = rgb.copy()
    rgba.putalpha(sil)
    f = im_.figura_recortada(rgba, plantilla.recorte)
    f, pos = im_.ubicar(f, plantilla, im_.apoyo(f), arte)
    capa = Image.new("RGBA", tam)
    capa.paste(f, pos, f)
    return capa.convert("RGB"), capa.getchannel("A")


def storyboard(
    boceto_figura: Image.Image,
    boceto_lugar: Image.Image,
    delante: Image.Image | None,
    plantilla: Plantilla | None,
    arte: Arte,
) -> tuple[Image.Image, Image.Image]:
    """Sus dos bocetos juntos y la parte visible de la figura (L). Lo que queda tapado (`delante`,
    lo elegido por la IA) sale de la figura y deja ver el lugar tal como lo dibujó."""
    tam = (arte.lienzo.ancho, arte.lienzo.alto)
    fig, sil = figura(boceto_figura, plantilla, arte)
    visible = ImageChops.subtract(sil, delante.convert("L").resize(tam)) if delante else sil
    lugar = boceto_lugar.convert("RGB").resize(tam)
    return Image.composite(fig, lugar, visible), visible


def acercar(sb: Image.Image, cabeza: Image.Image | None, parte: float) -> Image.Image:
    """Spec-960 D10: sus bocetos juntos, más de cerca, con la cabeza arriba del centro."""
    w, h = round(sb.width * parte), round(sb.height * parte)
    caja = cabeza and cabeza.convert("L").resize(sb.size).point(_umbral).getbbox()
    x0, y0, x1, y1 = caja or (0, 0, sb.width, sb.height)
    x = min(max(round((x0 + x1) / 2 - w / 2), 0), sb.width - w)
    y = min(max(round((y0 + y1) / 2 - h * 0.42), 0), sb.height - h)
    return sb.crop((x, y, x + w, y + h)).resize(sb.size, Image.Resampling.LANCZOS)


def _umbral(v: int) -> int:
    return 255 if v > 127 else 0


def entera(
    boceto_figura: Image.Image, boceto_lugar: Image.Image, plantilla: Plantilla | None, arte: Arte
) -> Image.Image:
    """Sus dos bocetos juntos con la figura entera: la imagen 2 que mira la IA al elegir."""
    return storyboard(boceto_figura, boceto_lugar, None, plantilla, arte)[0]


def lamina(boceto_lugar: Image.Image, mascaras: list[Image.Image], sil: Image.Image) -> Image.Image:
    """El boceto del lugar con cada cosa pintada de un color y su número (desde 1), y el contorno
    blanco de la figura: la IA elige números, no coordenadas (Spec-890 P1, ronda 4)."""
    tam = sil.size
    base = boceto_lugar.convert("RGB").resize(tam)
    im = base.copy()
    for k, m in enumerate(mascaras):
        tinte = Image.blend(base, Image.new("RGB", tam, TINTES[k % len(TINTES)]), 0.5)
        im = Image.composite(tinte, im, _binaria(m))
    d = ImageDraw.Draw(im)
    letra = ImageFont.load_default(size=40)
    for k, m in enumerate(mascaras):
        x, y = _adentro(_binaria(m))
        d.text(
            (x, y),
            str(k + 1),
            fill="white",
            font=letra,
            anchor="mm",
            stroke_width=5,
            stroke_fill="black",
        )
    borde = ImageChops.subtract(sil.filter(ImageFilter.MaxFilter(5)), sil)
    im.paste((255, 255, 255), mask=borde.point(lambda v: 255 if v > 60 else 0))
    return im


def mayoria(votos: list[list[int]], cuantas: int) -> list[int]:
    """Los números que eligió más de la mitad de las veces (y que existen, de 1 a `cuantas`)."""
    cuenta = Counter(n for v in votos for n in set(v))
    return sorted(n for n, k in cuenta.items() if 2 * k > len(votos) and 1 <= n <= cuantas)


def delante(mascaras: list[Image.Image], elegidas: list[int], tam: tuple[int, int]) -> Image.Image:
    """Lo que tapa a la figura: la unión de las cosas elegidas (números desde 1)."""
    out = Image.new("L", tam, 0)
    for n in elegidas:
        out = ImageChops.lighter(out, mascaras[n - 1].convert("L").resize(tam))
    return out


def _binaria(m: Image.Image) -> Image.Image:
    return m.convert("L").point(lambda v: 255 if v > 127 else 0)


def _adentro(m: Image.Image) -> tuple[int, int]:
    """Un punto bien adentro de la máscara, para escribir su número."""
    hondo = m.filter(ImageFilter.MinFilter(21))
    caja = hondo.getbbox() or m.getbbox() or (0, 0, m.width, m.height)
    cx, cy = (caja[0] + caja[2]) // 2, (caja[1] + caja[3]) // 2
    ref = hondo if hondo.getbbox() else m
    if ref.getpixel((cx, cy)):
        return cx, cy
    return next(
        (
            (x, y)
            for y in range(caja[1], caja[3], 4)
            for x in range(caja[0], caja[2], 4)
            if ref.getpixel((x, y))
        ),
        (cx, cy),
    )
