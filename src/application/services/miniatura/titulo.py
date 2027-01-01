"""Spec-850: el texto en la miniatura. Solo Python: ni GPU ni IA, y las 4 sin texto no se tocan.

Se prueban cortes de renglón, tamaños y lugares; se descartan los que tapan la cara, las luces
(ojos, calabaza) o la esquina de la duración; gana el que menos tapa y más grande queda. Blanco con
contorno oscuro y las palabras de acento en naranja o rojo (D7). Dos diseños, cada uno en una imagen
distinta (D2): `titulo_<diseño>.jpg` en la carpeta de la tanda.

Spec-950: el texto siempre se pone. Si con la regla de siempre no hay lugar (una figura que ocupa
casi todo), se cuida solo lo que se ve de ella; si tampoco, va donde menos tapa y se avisa. Y se
acomoda a mano (`acomodar`).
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
LETRA_MINIMA = 16
AIRE = 30  # lo que asoma la sombra alrededor del bloque
# Las reglas para ubicarlo, de la más a la menos exigente (Spec-950 D2).
SIEMPRE, LO_QUE_SE_VE, COMO_SEA = 0, 1, 2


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


def _cortes_sin_sueltas(ps: list[str], d: DisenoTitulo, arte: Arte) -> list[list[int]]:
    """Spec-950 D7: sin una palabra de enlace sola en un renglón («Y»), si hay otro corte."""
    todos = list(_cortes(ps, d, arte))
    sin = [
        c for c in todos if not any(len(f) == 1 and es_enlace(f[0][1], arte) for f in _filas(ps, c))
    ]
    return sin or todos


def cortes_a_mano(texto: str, arte: Arte) -> dict[int, list[int]]:
    """Spec-950 D3: el corte más parejo para cada cantidad de renglones."""
    ps = palabras(texto)
    out: dict[int, list[int]] = {}
    for k in range(1, min(arte.titulo.renglones_a_mano, len(ps)) + 1):

        def disparejo(c: list[int]) -> tuple[int, int]:
            filas = _filas(ps, c)
            feos = sum(es_enlace(f[-1][1], arte) for f in filas[:-1])
            return feos, max(sum(len(p) + 1 for _, p in f) for f in filas)

        bordes = ([0, *c, len(ps)] for c in itertools.combinations(range(1, len(ps)), k - 1))
        out[k] = min(([b - a for a, b in itertools.pairwise(x)] for x in bordes), key=disparejo)
    return out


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


def _lo_que_se_ve(im: Image.Image, figura: Image.Image, arte: Arte) -> Image.Image:
    """Spec-950 D2: lo más claro de la parte de arriba de la figura (una calavera, los cuernos).
    El resto es cuerpo oscuro: ahí el texto se lee y no esconde nada."""
    w, h = im.size
    caja = figura.getbbox()
    if not caja:
        return Image.new("L", (w, h))
    gris = im.convert("L").filter(ImageFilter.GaussianBlur(6))
    cuantos = gris.histogram(figura)
    falta, umbral = sum(cuantos) * arte.titulo.se_ve, 255
    while umbral > 0 and falta > cuantos[umbral]:
        falta -= cuantos[umbral]
        umbral -= 1
    # en una figura pareja no hay nada más claro que el resto: que no cuente toda
    mitad, medio = sum(cuantos) / 2, 0
    while mitad > cuantos[medio]:
        mitad -= cuantos[medio]
        medio += 1
    umbral = max(umbral, medio + 6)
    arriba = Image.new("L", (w, h))
    arriba.paste(255, (0, caja[1], w, caja[1] + round((caja[3] - caja[1]) * 0.7)))
    claro = ImageChops.multiply(gris.point(lambda v: 255 if v >= umbral else 0), figura)
    return _ensanchar(ImageChops.multiply(claro, arriba), 15)


def _mapas(
    im: Image.Image, alfa: Image.Image, arte: Arte, regla: int = SIEMPRE
) -> list[list[list[int]]]:
    """Lo prohibido (la cara y las luces), lo que cuesta tapar y lo movido del fondo."""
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
    luces = _ensanchar(luces, 21)
    if regla == SIEMPRE:
        prohibido = ImageChops.lighter(cara, luces)
    else:
        prohibido, figura = luces, _lo_que_se_ve(im, figura, arte)
        if regla == COMO_SEA:
            prohibido, figura = Image.new("L", (w, h)), ImageChops.lighter(figura, luces)
    g = im.convert("L")
    detalle = ImageChops.difference(g, g.filter(ImageFilter.GaussianBlur(10)))
    chico = (w // CELDA, h // CELDA)
    return [_integral(x.resize(chico, Image.Resampling.BOX)) for x in (prohibido, figura, detalle)]


def lugares(
    im: Image.Image,
    alfa: Image.Image,
    texto: str,
    diseno: str,
    arte: Arte,
    mapas=None,
    regla: int = SIEMPRE,
) -> list[Lugar]:
    """Los lugares posibles, del mejor al peor. Vacío: con esa `regla` no entra. Con COMO_SEA
    siempre hay alguno, aunque la letra quede chica."""
    t, d = arte.titulo, arte.titulo.disenos[diseno]
    ps = palabras(texto)
    w_, h_ = im.size
    prohibido, figura, detalle = mapas or _mapas(im, alfa, arte, regla)
    tapa_figura = {SIEMPRE: t.tapa_figura, LO_QUE_SE_VE: t.tapa_lo_que_se_ve, COMO_SEA: 1.0}[regla]
    cortes = _cortes(ps, d, arte) if regla == SIEMPRE else _cortes_sin_sueltas(ps, d, arte)
    anchos = [d.ancho[1], sum(d.ancho) / 2, d.ancho[0]]
    if regla == COMO_SEA:
        anchos.append(0.7)  # una frase larga necesita más ancho que el del diseño
    out: list[Lugar] = []
    for renglones in cortes:
        base = _medida(tuple(ps), tuple(renglones), diseno, arte)
        filas = _filas(ps, renglones)
        for frac in anchos:
            px = round(
                min(PX_BASE * frac * w_ / base[0], PX_BASE * d.alto * h_ / base[1], d.maximo)
            )
            if px < (LETRA_MINIMA if regla == COMO_SEA else d.minimo):
                continue
            w, h = (math.ceil(b * px / PX_BASE) + 3 for b in base)  # sin dibujarlo de nuevo
            if regla != COMO_SEA and d.llenar and w < 0.8 * frac * w_ and len(renglones) < len(ps):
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
                    if cuerpo > tapa_figura:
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
def pieza(t: TitleImage, arte: Arte) -> Image.Image:
    """El texto solo, transparente, con `AIRE` alrededor para la sombra. Es lo que se arrastra en
    la página (Spec-950 D5) y lo mismo que se pega en la foto."""
    ps, d = palabras(t.text), arte.titulo.disenos[t.design]
    tinta, contorno = bloque(ps, t.lines, t.px, d, arte)
    medida = (tinta.width + 2 * AIRE, tinta.height + 2 * AIRE)

    def capa(m: Image.Image) -> Image.Image:
        c = Image.new("L", medida)
        c.paste(m, (AIRE, AIRE))
        return c

    def color_de(rgb, m: Image.Image) -> Image.Image:
        c = Image.new("RGBA", medida, (*rgb, 0))
        c.putalpha(m)
        return c

    borde = capa(contorno)
    sombra = borde.filter(ImageFilter.GaussianBlur(9)).point(lambda v: round(v * 0.6))
    out = color_de(arte.titulo.oscuro, sombra)
    out.alpha_composite(color_de(arte.titulo.oscuro, borde))
    out.alpha_composite(color_de((255, 255, 255), capa(tinta)))
    if t.accent:
        solo, _ = bloque(ps, t.lines, t.px, d, arte, set(t.accent))
        out.alpha_composite(color_de(arte.titulo.colores[t.color], capa(solo)))
    return out


def dibujar(im: Image.Image, t: TitleImage, arte: Arte) -> Image.Image:
    """El texto de `t` sobre una copia de la imagen."""
    out, texto = im.convert("RGB"), pieza(t, arte)
    out.paste(texto, (t.x - AIRE, t.y - AIRE), texto)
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
    fotos = list(_imagenes(batch, carpeta))
    disenos = list(a.titulo.disenos)

    def mejores_de(regla: int, cuales: list[str], sin: set[str]) -> dict[str, dict[str, Lugar]]:
        out: dict[str, dict[str, Lugar]] = {d: {} for d in cuales}
        for plantilla, im, alfa in fotos:
            if plantilla in sin:
                continue
            mapas = _mapas(im, alfa, a, regla)
            for d in cuales:
                ls = lugares(im, alfa, thumb.input.title_text, d, a, mapas, regla)
                if ls:
                    out[d][plantilla] = ls[0]
        return out

    puestos: dict[str, tuple[str, Lugar, int]] = {}
    for regla in (SIEMPRE, LO_QUE_SE_VE, COMO_SEA):
        faltan = [d for d in disenos if d not in puestos]
        usadas = {p for p, _, _ in puestos.values()}
        if not faltan:
            break
        # con una sola foto, los dos diseños van en la misma
        libres = {p for p, _, _ in fotos} - usadas
        mejores = mejores_de(regla, faltan, usadas if libres else set())
        for d, p in _reparto(mejores).items():
            puestos[d] = (p, mejores[d][p], regla)
    batch.titles = []
    for d in disenos:
        if d not in puestos:
            continue
        plantilla, c, regla = puestos[d]
        t = _titulo(thumb.input, batch, d, plantilla, c, 0, a)
        t.revisar = regla == COMO_SEA
        _guardar(t, batch, carpeta, a)
        batch.titles.append(t)
    batch.title_tried = " ".join(thumb.input.title_text.split())
    return bool(batch.titles)


def _reparto(mejores: dict[str, dict[str, Lugar]]) -> dict[str, str]:
    """Qué foto le toca a cada diseño: la mayor cantidad en fotos distintas, y que menos tape."""
    disenos = list(mejores)
    validos = [
        {d: p for d, p in zip(disenos, c, strict=True) if p}
        for c in itertools.product(*([None, *mejores[d]] for d in disenos))
    ]
    validos = [v for v in validos if len(set(v.values())) == len(v)]
    return min(validos, key=lambda v: (-len(v), sum(mejores[d][p].costo for d, p in v.items())))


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
        for regla in (SIEMPRE, LO_QUE_SE_VE, COMO_SEA):
            ls = distintos(lugares(im, alfa, actual.text, diseno, a, regla=regla), a)
            if ls:
                break
        else:
            return False
        place = (actual.place + 1) % len(ls)
        c = ls[place]
        actual.lines, actual.px, actual.x, actual.y = c.renglones, c.px, c.x, c.y
        actual.place, actual.revisar = place, regla == COMO_SEA
        _guardar(actual, batch, carpeta, a)
        return True
    return False


def acomodar(
    thumb: Thumbnail,
    carpeta: Path,
    diseno: str,
    *,
    template: str,
    lines: list[int],
    px: int,
    x: int,
    y: int,
    arte: Arte | None = None,
) -> bool:
    """Spec-950 D3/D4: donde lo puso la persona, aunque tape algo. False si ese texto no está
    puesto, la foto no existe, los renglones no suman las palabras o es más grande que el cuadro."""
    a = arte or cargar_arte()
    batch = thumb.last_batch
    actual = next((t for t in batch.titles if t.design == diseno), None) if batch else None
    if actual is None or template not in {i.template for i in batch.images}:
        return False
    if min(lines, default=0) < 1 or sum(lines) != len(palabras(actual.text)):
        return False
    w, h = bloque(palabras(actual.text), lines, px, a.titulo.disenos[diseno], a)[1].size
    if w > a.lienzo.ancho or h > a.lienzo.alto:
        return False
    actual.template, actual.lines, actual.px = template, lines, px
    actual.x = min(max(x, 0), a.lienzo.ancho - w)
    actual.y = min(max(y, 0), a.lienzo.alto - h)
    actual.place, actual.revisar = 0, False
    _guardar(actual, batch, carpeta, a)
    return True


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
