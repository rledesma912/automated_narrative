"""Lo que hace Python con las imágenes (Spec-790 D15: ComfyUI hace una sola cosa por llamada;
el resto, acá). Puro Pillow, sin GPU: ubicar la figura (C3), el color (C5) y medir la luz.
Spec-890: Python no toca la foto; solo prepara los bocetos antes (`bocetos.py`) y pone el color.
"""

from __future__ import annotations

from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat

from src.application.services.miniatura.arte import Arte, Plantilla


# ── básicos ─────────────────────────────────────────────────────────────────────
def dilatar(m: Image.Image, radio: int) -> Image.Image:
    while radio > 0:
        paso = min(radio, 4)
        m = m.filter(ImageFilter.MaxFilter(paso * 2 + 1))
        radio -= paso
    return m


# ── recorte (E2) ──────────────────────────────────────────────────────────────────
def con_alfa(im: Image.Image, mascara: Image.Image) -> Image.Image:
    rgba = im.convert("RGB").copy()
    rgba.putalpha(mascara.convert("L").resize(im.size))
    return rgba


# ── la figura en el cuadro (C3) ───────────────────────────────────────────────────
def figura_recortada(fig: Image.Image, recorte: float) -> Image.Image:
    f = fig.convert("RGBA")
    caja = f.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if caja:
        f = f.crop(caja)
    if recorte < 1:
        f = f.crop((0, 0, f.width, round(f.height * recorte)))
    return f


def apoyo(fig: Image.Image) -> str:
    """«borde» si la figura llega cortada abajo (de la cintura para arriba); si no, «piso»."""
    a = fig.convert("RGBA").getchannel("A")
    caja = a.point(lambda v: 255 if v > 8 else 0).getbbox()
    if not caja:
        return "piso"
    a = a.crop(caja)
    fila = a.crop((0, a.height - 4, a.width, a.height)).point(lambda v: 255 if v > 32 else 0)
    lleno = fila.histogram()[255] / (fila.width * fila.height)
    # cortada a la cintura: la última fila está llena; parada: solo los pies
    return "borde" if lleno > 0.40 else "piso"


def ubicar(
    fig: Image.Image, p: Plantilla, apoyo_: str, arte: Arte
) -> tuple[Image.Image, tuple[int, int]]:
    ancho_c, alto_c = arte.lienzo.ancho, arte.lienzo.alto
    escala = p.alto * alto_c / fig.height
    f = fig.resize(
        (max(1, round(fig.width * escala)), max(1, round(fig.height * escala))),
        Image.Resampling.LANCZOS,
    )
    x = round(p.cx * ancho_c - f.width / 2)
    if p.recorte < 1 or apoyo_ == "borde":
        y = alto_c - f.height + (round(0.04 * alto_c) if p.recorte < 1 else 0)
    elif p.alto < 0.7:
        y = round(0.86 * alto_c - f.height)
    else:
        y = round(0.98 * alto_c - f.height)
    return f, (x, y)


# ── el color (C5, C5b, C5c) ───────────────────────────────────────────────────────
def acentos(im: Image.Image) -> Image.Image:
    """Las luces cálidas reales (la llama, la calabaza, los ojos que brillan, la pantalla de una
    lámpara), graduadas de 0 a 255. Spec-890: un umbral duro cortaba la luz de una lámpara sobre
    la pared en parches naranjas; la pared iluminada es cálida pero poco saturada y de brillo
    medio, así que ahora cuenta lo muy saturado (calabaza, ojos) o lo muy brillante (la lámpara)."""
    return ImageChops.lighter(_calidos(im, 0, 32), _calidos(im, 33, 45)).filter(
        ImageFilter.GaussianBlur(2)
    )


def _rampa(a: int, b: int):
    return lambda x: 0 if x <= a else 255 if x >= b else round(255 * (x - a) / (b - a))


def _calidos(im: Image.Image, h0: int, h1: int) -> Image.Image:
    h, s, v = im.convert("HSV").split()

    def tono(x: int) -> int:  # dentro de la banda, 255; se apaga en ~6 pasos de tono
        if h0 == 0 and x >= 240:
            return 255
        return max(0, 255 - max(h0 - x, x - h1, 0) * 40)

    saturado = ImageChops.multiply(s.point(_rampa(150, 195)), v.point(_rampa(60, 110)))
    brillante = ImageChops.multiply(s.point(_rampa(60, 100)), v.point(_rampa(185, 220)))
    return ImageChops.multiply(h.point(tono), ImageChops.lighter(saturado, brillante))


def desaturar(im: Image.Image, tope: float) -> Image.Image:
    m = acentos(im)
    h, s, v = im.convert("HSV").split()
    ref = ImageChops.multiply(
        ImageChops.invert(m).point(lambda x: 255 if x > 128 else 0),
        v.point(lambda x: 255 if x > 40 else 0),
    )
    sat = ImageStat.Stat(s, ref).mean[0] if ref.getbbox() else 0
    k = min(1.0, tope / sat) if sat else 1.0
    bajo = Image.merge("HSV", (h, s.point(lambda x: round(x * k)), v)).convert("RGB")
    return Image.composite(im, bajo, m)


def entonar(im: Image.Image, colores, fuerza: float) -> Image.Image:
    sombras, medios, luces = (tuple(c) for c in colores)
    gris = ImageOps.grayscale(im)
    tenida = ImageOps.colorize(gris, black=sombras, mid=medios, white=luces)
    out = Image.blend(gris.convert("RGB"), tenida, fuerza)
    return Image.composite(im.convert("RGB"), out, acentos(im))


def luz_calida(im: Image.Image, alfa: Image.Image, colores, fuerza: float) -> Image.Image:
    """Halloween (Spec-860 D2): todo gris; el naranja sale de la luz que hay en la figura (la
    calabaza) y de lo que ella alumbra."""
    alfa = alfa.convert("L").resize(im.size)
    gris = ImageOps.grayscale(im)
    sombras, medios, luces = (tuple(c) for c in colores)
    tibio = ImageOps.colorize(gris, black=sombras, mid=medios, white=luces)
    ac = ImageChops.multiply(acentos(im), alfa.point(lambda v: 255 if v > 128 else 0))
    cerca = dilatar(ac.point(lambda v: 255 if v > 64 else 0), 12)
    cerca = cerca.filter(ImageFilter.GaussianBlur(60))
    cerca = ImageChops.multiply(cerca, alfa).point(lambda v: round(v * fuerza))
    return Image.composite(
        im.convert("RGB"), Image.composite(tibio, gris.convert("RGB"), cerca), ac
    )


def colorear(im: Image.Image, alfa: Image.Image, color: str, tono: str, arte: Arte) -> Image.Image:
    """D23 + D25: blanco y negro, o desaturado con el tono del lugar (o Halloween)."""
    if color == "byn":
        return ImageOps.grayscale(im).convert("RGB")
    t = arte.tonos[tono]
    if t.figura:
        return luz_calida(im, alfa, t.colores, t.fuerza)
    return entonar(desaturar(im, arte.color.tope_desaturado), t.colores, t.fuerza)


def medir_luz(im: Image.Image) -> dict[str, int]:
    """La luz de una imagen (Spec-820 §1.1): media, p5 y p95 de la luminancia."""
    g = im.convert("L")
    hist, n = g.histogram(), g.width * g.height

    def pc(q: float) -> int:
        acum = 0
        for i, v in enumerate(hist):
            acum += v
            if acum >= n * q:
                return i
        return 255

    return {"media": round(ImageStat.Stat(g).mean[0]), "p5": pc(0.05), "p95": pc(0.95)}


def sobre_gris(figura: Image.Image, gris: int = 128) -> Image.Image:
    """La pieza con alfa sobre un fondo gris liso (la referencia de la criatura para Qwen)."""
    f = figura.convert("RGBA")
    plano = Image.new("RGBA", f.size, (gris, gris, gris, 255))
    plano.alpha_composite(f)
    return plano.convert("RGB")
