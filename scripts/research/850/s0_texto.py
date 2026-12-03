"""Spec-850 S0: el texto en la miniatura, solo Python (sin GPU ni IA).
Uso: uv run python scripts/research/850/s0_texto.py <carpeta_tanda> <salida> "FRASE" [opciones…]
Las opciones: los <clave>.jpg con su <clave>_alfa.png. Arma los dos diseños en cada una."""

import itertools
import os
import json
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat

FUENTE = "assets/fonts/NotoSerifSC-ExtraBold.ttf"
W, H, E = 1280, 720, 8  # E: el mapa se evalúa en celdas de 8 px
MARGEN = 40
DURACION = (W - 200, H - 100, W, H)  # la esquina de YouTube
CHICAS = set("DE DEL EL LA LAS LOS AL EN CON A Y MI ME SU SI TE LO POR UN UNA SE QUE PARA".split())
# del cuerpo de la letra grande: ancho máximo y mínimo del bloque, cuerpo mínimo legible
DISENOS = {
    "grande": {"ancho": (0.36, 0.48), "renglones": (2, 4), "chicas": 0.62, "minimo": 64, "alto": 0.72},
    "sobrio": {"ancho": (0.24, 0.40), "renglones": (1, 3), "chicas": 1.0, "minimo": 48, "alto": 0.32},
}


COLORES = {"naranja": (255, 106, 26), "rojo": (226, 32, 24)}


def acento(frase):
    """Las palabras en color: las de ACENTO o, si no, la última palabra fuerte."""
    if "ACENTO" in os.environ:
        return set(os.environ["ACENTO"].upper().split())
    fuertes = [p for p in frase.upper().split() if p not in CHICAS]
    return set(fuertes[-1:])


@lru_cache(None)
def letra(px):
    return ImageFont.truetype(FUENTE, px)


def cortes(palabras, k_min, k_max, chica):
    n = len(palabras)
    for k in range(min(k_min, n), min(k_max, n) + 1):
        for c in itertools.combinations(range(1, n), k - 1):
            b = [0, *c, n]
            ls = [palabras[x:y] for x, y in zip(b, b[1:], strict=False)]
            # un renglón no termina en una palabra de enlace (salvo que sea la única)
            if any(r[-1] in CHICAS for r in ls[:-1] if len(r) > 1):
                continue
            yield ls


def bloque(ls, px, chica, solo=None):
    """Máscara del bloque (blanco) con todas las líneas alineadas a la izquierda, y su contorno."""
    borde = max(3, round(px * 0.075))
    filas, ancho = [], 0
    for ls_ in ls:
        x, tramo = 0, []
        for p in ls_:
            t = round(px * (chica if p in CHICAS else 1))
            f = letra(t)
            tramo.append((p, f, x))
            x += f.getlength(p) + px * 0.22
        filas.append((tramo, max(f.size for _, f, _ in tramo)))
        ancho = max(ancho, x - px * 0.22)
    paso = [round(t * 1.02) for _, t in filas]
    tam = (round(ancho) + 2 * borde + 4, sum(paso) + 2 * borde + round(px * 0.1))
    m = Image.new("L", tam)
    c = Image.new("L", tam)
    dm, dc = ImageDraw.Draw(m), ImageDraw.Draw(c)
    y = borde
    for (tramo, t), p_ in zip(filas, paso, strict=True):
        base = y + round(t * 0.90)
        for p, f, x in tramo:
            if solo is None or p in solo:
                dm.text((x + borde, base), p, font=f, fill=255, anchor="ls")
            dc.text((x + borde, base), p, font=f, fill=255, anchor="ls", stroke_width=borde)
        y += p_
    caja = c.getbbox()
    return m.crop(caja), c.crop(caja)


def integral(im):
    w, h = im.size
    d, out = im.tobytes(), [[0] * (w + 1)]
    for y in range(h):
        s, fila = 0, [0]
        for x in range(w):
            s += d[y * w + x]
            fila.append(out[y][x + 1] + s)
        out.append(fila)
    return out


def suma(I, x0, y0, x1, y1):
    return I[y1][x1] - I[y0][x1] - I[y1][x0] + I[y0][x0]


def mapas(im, alfa):
    duro = alfa.convert("L").resize((W, H)).point(lambda v: 255 if v > 100 else 0)
    caja = duro.getbbox() or (0, 0, 1, 1)
    x0, y0, x1, y1 = caja
    alto = y1 - y0
    cara = Image.new("L", (W, H))
    cara.paste(duro.crop((0, y0, W, y0 + round(alto * 0.48))), (0, y0))
    cara = cara.filter(ImageFilter.MaxFilter(25))
    # los acentos (calabaza, ojos): tampoco se tapan
    h, s, v = im.convert("HSV").split()
    vivos = ImageChops.multiply(s.point(lambda q: 255 if q > 140 else 0), v.point(lambda q: 255 if q > 150 else 0))
    cara = ImageChops.lighter(cara, vivos.filter(ImageFilter.MaxFilter(21)))
    g = im.convert("L")
    detalle = ImageChops.difference(g, g.filter(ImageFilter.GaussianBlur(10)))
    chico = (W // E, H // E)
    return [integral(x.resize(chico, Image.Resampling.BOX)) for x in (cara, duro, detalle)]


def candidatos(im, alfa, frase, dis):
    d = DISENOS[dis]
    C, F, D = mapas(im, alfa)
    ps = frase.upper().split()
    out = []
    for ls in cortes(ps, *d["renglones"], d["chicas"]):
        base = bloque(ls, 100, d["chicas"])[1].size
        for frac in (d["ancho"][1], sum(d["ancho"]) / 2, d["ancho"][0]):
            px = round(100 * min(frac * W / base[0], d["alto"] * H / base[1], 1.7 if dis == "grande" else 1.0))
            if px < d["minimo"]:
                continue
            w, h = (round(b * px / 100) for b in base)
            if w < 0.8 * frac * W and len(ls) < len(ps) and dis == "grande":
                continue
            for y in range(MARGEN, H - MARGEN - h + 1, 24):
                for x in range(MARGEN, W - MARGEN - w + 1, 24):
                    if x + w > DURACION[0] and y + h > DURACION[1]:
                        continue
                    r = (x // E, y // E, -(-(x + w) // E), -(-(y + h) // E))
                    n = (r[2] - r[0]) * (r[3] - r[1]) * 255
                    tapa_cara = suma(C, *r) / n
                    if tapa_cara > 0.005:
                        continue
                    cuerpo = suma(F, *r) / n
                    if cuerpo > 0.10:
                        continue
                    area = w * h / (W * H)
                    desborde = min(abs(x - MARGEN), abs(W - MARGEN - x - w)) / W
                    costo = 5 * cuerpo + 2.2 * suma(D, *r) / n - 1.6 * area - 0.10 * px / 100 + 0.35 * desborde
                    costo += 0.12 * abs(h / w - 0.75) if dis == "grande" else 0.25 * max(0, len(ls) - 2)
                    if dis == "sobrio":
                        costo += 0.3 * sum(len(r) == 1 and r[0] in CHICAS for r in ls)
                    out.append((costo, ls, px, x, y, w, h))
    out.sort(key=lambda c: c[0])
    return out


def poner(im, c, dis, color, palabras):
    _, ls, px, x, y, _, _ = c
    m, borde = bloque(ls, px, DISENOS[dis]["chicas"])
    out = im.convert("RGB").copy()
    negro = Image.new("RGB", out.size, (6, 7, 9))
    cap = Image.new("L", out.size)
    cap.paste(borde, (x, y))
    sombra = cap.filter(ImageFilter.GaussianBlur(9)).point(lambda v: round(v * 0.6))
    out = Image.composite(negro, out, sombra)
    out = Image.composite(negro, out, cap)
    cap = Image.new("L", out.size)
    cap.paste(m, (x, y))
    out = Image.composite(Image.new("RGB", out.size, (255, 255, 255)), out, cap)
    if not palabras:
        return out
    # el color, solo en las palabras de acento: la misma tinta, dibujada solo con ellas
    solo, _ = bloque(ls, px, DISENOS[dis]["chicas"], palabras)
    cap = Image.new("L", out.size)
    cap.paste(solo, (x, y))
    return Image.composite(Image.new("RGB", out.size, COLORES[color]), out, cap)


def main():
    tanda, salida, frase = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    salida.mkdir(parents=True, exist_ok=True)
    claves = sys.argv[4:] or sorted(p.stem for p in tanda.glob("*.jpg"))
    for k in claves:
        im = Image.open(tanda / f"{k}.jpg").convert("RGB")
        alfa = Image.open(tanda / f"{k}_alfa.png")
        for dis in DISENOS:
            cs = candidatos(im, alfa, frase, dis)
            if not cs:
                print(k, dis, "NO ENTRA")
                continue
            poner(im, cs[0], dis, os.environ.get("COLOR", "naranja"), acento(frase)).save(salida / f"{k}_{dis}.jpg", quality=92)
            c = cs[0]
            print(k, dis, round(c[0], 3), [" ".join(r) for r in c[1]], c[2:], len(cs))


main()
