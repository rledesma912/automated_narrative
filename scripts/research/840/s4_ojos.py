"""Spec-840 S4: los ojos rojos vuelven desde la foto (Python, sin placa).

La foto trae los ojos rojos y el mate y el color los apagan. Se buscan las manchas rojas chicas
de la foto, dentro de la figura y cerca de donde la composición tenía ojos, y se encienden en el
JPG final en el mismo lugar. Si la foto no tiene ninguna, no se inventa nada.
Uso: PYTHONPATH=. uv run python scripts/research/840/s4_ojos.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from src.application.services.miniatura import imagen as im_

AQUI = Path(__file__).parent
T = (1280, 720)
CERCA, MAX_MANCHA = 75, 500
NUCLEO, BRILLO = (255, 70, 50), (255, 20, 12)


def manchas(m: Image.Image) -> list[list[tuple[int, int]]]:
    px, (w, h) = m.load(), m.size
    vistos, out = set(), []
    for y in range(h):
        for x in range(w):
            if not px[x, y] or (x, y) in vistos:
                continue
            pila, grupo = [(x, y)], []
            vistos.add((x, y))
            while pila:
                a, b = pila.pop()
                grupo.append((a, b))
                for n in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                    if 0 <= n[0] < w and 0 <= n[1] < h and px[n] and n not in vistos:
                        vistos.add(n)
                        pila.append(n)
            out.append(grupo)
    return out


def centro(g):
    return sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g)


def ojos(foto: Image.Image, comp: Image.Image, figura: Image.Image) -> list[list]:
    r, g, b = foto.split()
    otros = ImageChops.lighter(g, b)
    rojo = ImageChops.subtract(r, otros.point(lambda v: min(255, int(v * 1.45))))
    rojo = rojo.point(lambda v: 255 if v > 12 else 0)
    rojo = ImageChops.multiply(rojo, figura.point(lambda v: 255 if v > 128 else 0))
    antes = [centro(m) for m in manchas(im_.acentos(comp).point(lambda v: 255 if v > 64 else 0))]
    px = foto.load()
    buenas = []
    for m in manchas(rojo):
        x, y = centro(m)
        if 6 <= len(m) <= MAX_MANCHA and any(
            (x - a) ** 2 + (y - c) ** 2 < CERCA**2 for a, c in antes
        ):
            fuerza = max(px[p][0] - max(px[p][1:]) for p in m)
            # el corazón de la mancha: los más rojos, así el ojo no sale enorme
            nucleo = [p for p in m if px[p][0] - max(px[p][1:]) >= 0.7 * fuerza]
            buenas.append((fuerza, nucleo))
    buenas.sort(key=lambda t: -t[0])
    elegidas: list[list] = []
    for _, m in buenas:
        x, y = centro(m)
        # el segundo: a una distancia de ojos y casi a la misma altura
        if not elegidas or (
            18 < abs(x - centro(elegidas[0])[0]) < 80 and abs(y - centro(elegidas[0])[1]) < 28
        ):
            elegidas.append(m)
    return elegidas[:2]


def encender(jpg: Image.Image, ms: list[list]) -> Image.Image:
    mascara = Image.new("L", jpg.size, 0)
    d = ImageDraw.Draw(mascara)
    for m in ms:
        (x, y), radio = centro(m), min(5.5, max(3.0, (len(m) / 3.14) ** 0.5))
        d.ellipse((x - radio, y - radio * 0.75, x + radio, y + radio * 0.75), 255)
    halo = mascara.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(3))
    out = Image.composite(ImageChops.screen(jpg, Image.new("RGB", jpg.size, BRILLO)), jpg, halo)
    return Image.composite(
        Image.new("RGB", jpg.size, NUCLEO), out, mascara.filter(ImageFilter.GaussianBlur(1))
    )


def main() -> None:
    hoja = Image.new("RGB", (1600, 1200))
    k = 0
    for lado in "ab":
        base = AQUI / "salidas" / "s3" / lado / "tanda_1"
        for clave in ("fiel", "fiel_foto", "parecida_angulo", "parecida_pose"):

            def leer(s, modo="RGB", base=base, clave=clave):
                return Image.open(base / f"{clave}{s}").convert(modo).resize(T)

            jpg, fig, comp = leer(".jpg"), leer("_alfa.png", "L"), leer("_comp.png")
            ms = ojos(leer("_foto.png"), comp, fig)
            out = encender(jpg, ms)
            out.save(base / f"{clave}_ojos.jpg", quality=92)
            print(lado, clave, [(len(m), tuple(map(round, centro(m)))) for m in ms])
            cx, cy = centro([centro(m) for m in ms]) if ms else (380, 250)
            caja = (int(cx) - 150, int(cy) - 112, int(cx) + 150, int(cy) + 112)
            hoja.paste(jpg.crop(caja).resize((400, 300)), ((k % 2) * 800, k // 2 * 300))
            hoja.paste(out.crop(caja).resize((400, 300)), ((k % 2) * 800 + 400, k // 2 * 300))
            k += 1
    hoja.save(AQUI / "salidas" / "s4_ojos_hoja.jpg", quality=90)


if __name__ == "__main__":
    main()
