"""Spec-850: el texto en la miniatura. Solo Python: ni GPU ni IA, y las 4 sin texto no se tocan.

Se prueban cortes de renglón, tamaños y lugares; se descartan los que tapan la cara, las luces
(ojos, calabaza) o la esquina de la duración; gana el que menos tapa y más grande queda. Blanco con
contorno oscuro y las palabras de acento en naranja o rojo (D7). Dos diseños, cada uno en una imagen
distinta (D2): `titulo_<diseño>.jpg` en la carpeta de la tanda.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from src.application.services.miniatura.arte import Arte, DisenoTitulo
from src.application.services.miniatura.arte import arte as cargar_arte
from src.domain.thumbnail import Batch, Thumbnail, ThumbnailInput, TitleImage

FUENTE = Path(__file__).resolve().parents[4] / "assets" / "fonts" / "NotoSerifSC-ExtraBold.ttf"
CELDA = 8  # los lugares se evalúan en un mapa de celdas de 8 px
PASO = 32  # múltiplo de CELDA
PX_BASE = 100


@dataclass
class Lugar:
    costo: float
    renglones: list[int]  # cuántas palabras lleva cada renglón
    px: int
    x: int
    y: int
    ancho: int
    alto: int


def palabras(texto: str) -> list[str]:
    return texto.upper().split()


def es_enlace(palabra: str, arte: Arte) -> bool:
    return palabra.strip('.,;:¡!¿?«»"()') in arte.titulo.enlaces


def acento(i: ThumbnailInput, arte: Arte) -> list[int]:
    """D7: las palabras en color: las que eligió Yael o, si no eligió, la última que no es enlace."""
    ps = palabras(i.title_text)
    if i.title_accent is not None:
        return [k for k in i.title_accent if 0 <= k < len(ps)]
    fuertes = [k for k, p in enumerate(ps) if not es_enlace(p, arte)]
    return fuertes[-1:]


def color(i: ThumbnailInput, arte: Arte) -> str:
    """D7: el que eligió Yael; si no, naranja con Halloween y rojo en el resto."""
    if i.title_color in arte.titulo.colores:
        return i.title_color
    halloween = arte.tonos[arte.tono_valido(i.tone, i.place_description)].figura
    return arte.titulo.con_halloween if halloween and i.color != "byn" else arte.titulo.por_defecto


# ── el bloque de texto ────────────────────────────────────────────────────────────────
@lru_cache(maxsize=256)
def _letra(px: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FUENTE), px)


def _filas(ps: list[str], renglones: list[int]) -> list[list[tuple[int, str]]]:
    it = iter(enumerate(ps))
    return [list(itertools.islice(it, n)) for n in renglones]


def bloque(
    ps: list[str], renglones: list[int], px: int, d: DisenoTitulo, arte: Arte, solo=None
) -> tuple[Image.Image, Image.Image]:
    """(la tinta, el contorno) del texto, recortados igual. Con `solo`, la tinta de esas palabras."""
    borde = max(3, round(px * arte.titulo.contorno))
    hueco = px * 0.22
    filas, ancho = [], 0.0
    for fila in _filas(ps, renglones):
        x, tramo = 0.0, []
        for k, p in fila:
            f = _letra(round(px * (d.enlaces if es_enlace(p, arte) else 1)))
            tramo.append((k, p, f, x))
            x += f.getlength(p) + hueco
        filas.append((tramo, max(f.size for _, _, f, _ in tramo)))
        ancho = max(ancho, x - hueco)
    alto = sum(round(t * 1.02) for _, t in filas) + 2 * borde + round(px * 0.35)
    tinta = Image.new("L", (round(ancho) + 2 * borde + 4, alto))
    contorno = tinta.copy()
    dt, dc = ImageDraw.Draw(tinta), ImageDraw.Draw(contorno)
    y = borde + round(px * 0.15)  # lugar para las tildes de las mayúsculas
    for tramo, t in filas:
        base = y + round(t * 0.90)
        for k, p, f, x in tramo:
            if solo is None or k in solo:
                dt.text((x + borde, base), p, font=f, fill=255, anchor="ls")
            dc.text((x + borde, base), p, font=f, fill=255, anchor="ls", stroke_width=borde)
        y += round(t * 1.02)
    caja = contorno.getbbox()
    return tinta.crop(caja), contorno.crop(caja)


def _cortes(ps: list[str], d: DisenoTitulo, arte: Arte) -> Iterator[list[int]]:
    n = len(ps)
    for k in range(min(d.renglones[0], n), min(d.renglones[1], n) + 1):
        for c in itertools.combinations(range(1, n), k - 1):
            bordes = [0, *c, n]
            tramos = list(itertools.pairwise(bordes))
            # un renglón no termina en una palabra de enlace, salvo que vaya sola
            if any(b - a > 1 and es_enlace(ps[b - 1], arte) for a, b in tramos[:-1]):
                continue
            yield [b - a for a, b in tramos]


def _medida(ps: tuple, renglones: tuple, diseno: str, arte: Arte) -> tuple[int, int]:
    """El tamaño del bloque a PX_BASE. Se guarda: es el mismo en las 4 imágenes."""
    clave = (ps, renglones, diseno)
    if clave not in _MEDIDAS:
        if len(_MEDIDAS) > 4000:
            _MEDIDAS.clear()
        d = arte.titulo.disenos[diseno]
        _MEDIDAS[clave] = bloque(list(ps), list(renglones), PX_BASE, d, arte)[1].size
    return _MEDIDAS[clave]


_MEDIDAS: dict[tuple, tuple[int, int]] = {}


# ── dónde va ──────────────────────────────────────────────────────────────────────────
def _integral(im: Image.Image) -> list[list[int]]:
    w, h = im.size
    datos, out = im.tobytes(), [[0] * (w + 1)]
    for y in range(h):
        s, fila = 0, [0]
        for x in range(w):
            s += datos[y * w + x]
            fila.append(out[y][x + 1] + s)
        out.append(fila)
    return out


def _suma(tabla, x0: int, y0: int, x1: int, y1: int) -> int:
    return tabla[y1][x1] - tabla[y0][x1] - tabla[y1][x0] + tabla[y0][x0]


def _ensanchar(m: Image.Image, lado: int) -> Image.Image:
    """Dilata a un cuarto del tamaño (a tamaño real tardaba 0,7 s por imagen)."""
    chico = m.resize((m.width // 4, m.height // 4), Image.Resampling.BOX)
    chico = chico.point(lambda v: 255 if v > 64 else 0)
    impar = max(3, 2 * round(lado / 8) + 1)
    return chico.filter(ImageFilter.MaxFilter(impar)).resize(m.size, Image.Resampling.NEAREST)


def _mapas(im: Image.Image, alfa: Image.Image) -> list[list[list[int]]]:
    """Lo prohibido (la cara y las luces), la figura entera y lo movido del fondo."""
    w, h = im.size
    figura = alfa.convert("L").resize((w, h)).point(lambda v: 255 if v > 100 else 0)
    cara = Image.new("L", (w, h))
    caja = figura.getbbox()
    if caja:
        y0, y1 = caja[1], caja[3]
        cara.paste(figura.crop((0, y0, w, y0 + round((y1 - y0) * 0.48))), (0, y0))
        cara = _ensanchar(cara, 25)
    _, s, v = im.convert("HSV").split()
    luces = ImageChops.multiply(
        s.point(lambda q: 255 if q > 140 else 0), v.point(lambda q: 255 if q > 150 else 0)
    )
    prohibido = ImageChops.lighter(cara, _ensanchar(luces, 21))
    g = im.convert("L")
    detalle = ImageChops.difference(g, g.filter(ImageFilter.GaussianBlur(10)))
    chico = (w // CELDA, h // CELDA)
    return [_integral(x.resize(chico, Image.Resampling.BOX)) for x in (prohibido, figura, detalle)]


def lugares(
    im: Image.Image, alfa: Image.Image, texto: str, diseno: str, arte: Arte, mapas=None
) -> list[Lugar]:
    """Los lugares posibles, del mejor al peor. Vacío: no entra a un tamaño legible."""
    t, d = arte.titulo, arte.titulo.disenos[diseno]
    ps = palabras(texto)
    w_, h_ = im.size
    prohibido, figura, detalle = mapas or _mapas(im, alfa)
    out: list[Lugar] = []
    for renglones in _cortes(ps, d, arte):
        base = _medida(tuple(ps), tuple(renglones), diseno, arte)
        filas = _filas(ps, renglones)
        for frac in (d.ancho[1], sum(d.ancho) / 2, d.ancho[0]):
            px = round(
                min(PX_BASE * frac * w_ / base[0], PX_BASE * d.alto * h_ / base[1], d.maximo)
            )
            if px < d.minimo:
                continue
            w, h = (math.ceil(b * px / PX_BASE) + 3 for b in base)  # sin dibujarlo de nuevo
            if d.llenar and w < 0.8 * frac * w_ and len(renglones) < len(ps):
                continue
            fijo = -1.6 * w * h / (w_ * h_) - 0.10 * px / 100
            if d.llenar:
                fijo += 0.12 * abs(h / w - 0.75)
            else:
                solas = sum(len(f) == 1 and es_enlace(f[0][1], arte) for f in filas)
                fijo += 0.25 * max(0, len(filas) - 2) + 0.3 * solas
            for y in range(t.margen, h_ - t.margen - h + 1, PASO):
                for x in range(t.margen, w_ - t.margen - w + 1, PASO):
                    if x + w > w_ - t.duracion[0] and y + h > h_ - t.duracion[1]:
                        continue
                    r = (
                        x // CELDA,
                        y // CELDA,
                        min(w_ // CELDA, -(-(x + w) // CELDA)),
                        min(h_ // CELDA, -(-(y + h) // CELDA)),
                    )
                    n = (r[2] - r[0]) * (r[3] - r[1]) * 255
                    if _suma(prohibido, *r) / n > t.tapa_cara:
                        continue
                    cuerpo = _suma(figura, *r) / n
                    if cuerpo > t.tapa_figura:
                        continue
                    lejos = min(abs(x - t.margen), abs(w_ - t.margen - x - w)) / w_
                    costo = fijo + 5 * cuerpo + 2.2 * _suma(detalle, *r) / n + 0.35 * lejos
                    out.append(Lugar(costo, renglones, px, x, y, w, h))
    return sorted(out, key=lambda c: c.costo)


def distintos(todos: list[Lugar], arte: Arte) -> list[Lugar]:
    """Los mejores lugares que se notan distintos entre sí («Probar otro lugar»)."""
    elegidos: list[Lugar] = []
    for c in todos:
        if all(
            abs(c.x + c.ancho / 2 - o.x - o.ancho / 2) > arte.titulo.distancia * arte.lienzo.ancho
            or abs(c.y + c.alto / 2 - o.y - o.alto / 2) > arte.titulo.distancia * arte.lienzo.alto
            for o in elegidos
        ):
            elegidos.append(c)
        if len(elegidos) == arte.titulo.lugares:
            break
    return elegidos


# ── dibujar y guardar ─────────────────────────────────────────────────────────────────
def dibujar(im: Image.Image, t: TitleImage, arte: Arte) -> Image.Image:
    """El texto de `t` sobre una copia de la imagen."""
    out = im.convert("RGB")
    ps, d = palabras(t.text), arte.titulo.disenos[t.design]
    tinta, contorno = bloque(ps, t.lines, t.px, d, arte)
    oscuro = Image.new("RGB", out.size, tuple(arte.titulo.oscuro))

    def capa(m: Image.Image) -> Image.Image:
        c = Image.new("L", out.size)
        c.paste(m, (t.x, t.y))
        return c

    borde = capa(contorno)
    sombra = borde.filter(ImageFilter.GaussianBlur(9)).point(lambda v: round(v * 0.6))
    out = Image.composite(oscuro, out, sombra)
    out = Image.composite(oscuro, out, borde)
    out = Image.composite(Image.new("RGB", out.size, (255, 255, 255)), out, capa(tinta))
    if t.accent:
        solo, _ = bloque(ps, t.lines, t.px, d, arte, set(t.accent))
        acentuado = Image.new("RGB", out.size, tuple(arte.titulo.colores[t.color]))
        out = Image.composite(acentuado, out, capa(solo))
    return out


def _guardar(t: TitleImage, batch: Batch, carpeta: Path, arte: Arte) -> None:
    tanda = carpeta / f"tanda_{batch.n}"
    with Image.open(tanda / f"{t.template}.jpg") as im:
        dibujar(im, t, arte).save(carpeta / t.file, quality=arte.lienzo.calidad_jpg)


def _titulo(
    i: ThumbnailInput, batch: Batch, diseno: str, plantilla: str, c: Lugar, place: int, arte: Arte
) -> TitleImage:
    return TitleImage(
        design=diseno,
        template=plantilla,
        file=f"tanda_{batch.n}/titulo_{diseno}.jpg",
        text=" ".join(i.title_text.split()),
        accent=acento(i, arte),
        color=color(i, arte),
        lines=c.renglones,
        px=c.px,
        x=c.x,
        y=c.y,
        place=place,
    )


def _imagenes(batch: Batch, carpeta: Path) -> Iterator[tuple[str, Image.Image, Image.Image]]:
    for img in batch.images:
        jpg = carpeta / img.file
        alfa = jpg.with_name(f"{jpg.stem}_alfa.png")
        if jpg.exists() and alfa.exists():
            yield img.template, Image.open(jpg).convert("RGB"), Image.open(alfa)


def poner(thumb: Thumbnail, carpeta: Path, arte: Arte | None = None) -> bool:
    """Pone el texto en dos imágenes distintas de la última tanda. False si no entra en ninguna."""
    a = arte or cargar_arte()
    batch = thumb.last_batch
    if batch is None or not palabras(thumb.input.title_text):
        return False
    mejores: dict[str, dict[str, Lugar]] = {d: {} for d in a.titulo.disenos}
    for plantilla, im, alfa in _imagenes(batch, carpeta):
        mapas = _mapas(im, alfa)
        for diseno in a.titulo.disenos:
            ls = lugares(im, alfa, thumb.input.title_text, diseno, a, mapas)
            if ls:
                mejores[diseno][plantilla] = ls[0]
    disenos = list(a.titulo.disenos)
    opciones = [[None, *mejores[d]] for d in disenos]

    def valor(pares) -> tuple[int, float]:
        puestos = [(d, p) for d, p in zip(disenos, pares, strict=True) if p]
        return -len(puestos), sum(mejores[d][p].costo for d, p in puestos)

    validos = [
        c
        for c in itertools.product(*opciones)
        if len([p for p in c if p]) == len({p for p in c if p})
    ]
    elegido = min(validos, key=valor)
    batch.titles = []
    for diseno, plantilla in zip(disenos, elegido, strict=True):
        if plantilla is None:
            continue
        t = _titulo(thumb.input, batch, diseno, plantilla, mejores[diseno][plantilla], 0, a)
        _guardar(t, batch, carpeta, a)
        batch.titles.append(t)
    batch.title_tried = " ".join(thumb.input.title_text.split())
    return bool(batch.titles)


def otro_lugar(thumb: Thumbnail, carpeta: Path, diseno: str, arte: Arte | None = None) -> bool:
    """El siguiente mejor lugar de esa imagen; después del último, vuelve al primero."""
    a = arte or cargar_arte()
    batch = thumb.last_batch
    actual = next((t for t in batch.titles if t.design == diseno), None) if batch else None
    if actual is None:
        return False
    for plantilla, im, alfa in _imagenes(batch, carpeta):
        if plantilla != actual.template:
            continue
        ls = distintos(lugares(im, alfa, actual.text, diseno, a), a)
        if not ls:
            return False
        place = (actual.place + 1) % len(ls)
        c = ls[place]
        actual.lines, actual.px, actual.x, actual.y = c.renglones, c.px, c.x, c.y
        actual.place = place
        _guardar(actual, batch, carpeta, a)
        return True
    return False


def redibujar(thumb: Thumbnail, carpeta: Path, arte: Arte | None = None) -> None:
    """Cambió el color de la imagen o el del texto: lo mismo, en el mismo lugar. Las palabras en
    color solo si el texto puesto es el cargado."""
    a = arte or cargar_arte()
    batch = thumb.last_batch
    if batch is None:
        return
    for t in batch.titles:
        if t.text == " ".join(thumb.input.title_text.split()):
            t.accent, t.color = acento(thumb.input, a), color(thumb.input, a)
        _guardar(t, batch, carpeta, a)
