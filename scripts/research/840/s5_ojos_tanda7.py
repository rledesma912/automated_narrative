"""Spec-840 S5: los ojos rojos de la tanda 7 (congelada). Solo Python y un solo cambio.

El ojo se copia de la foto (su forma y su brillo), no se pinta. Si en la foto no hay ojo rojo, no
se inventa. Afuera de los ojos la imagen queda idéntica: se comprueba.
Uso: PYTHONPATH=.:scripts/research/840 uv run python scripts/research/840/s5_ojos_tanda7.py
"""

from pathlib import Path

import s4_ojos as s4
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

AQUI = Path(__file__).parent
T7 = Path("data/dev/miniaturas/7c1518a2-4091-467a-8837-5b645e00000d/tanda_7")
SALIDA = AQUI / "salidas" / "s5"
RADIO = 9


def ojos(foto: Image.Image, comp: Image.Image, figura: Image.Image) -> list[tuple[float, float]]:
    """Los centros. Cerca de los ojos de la composición; si ella no los tiene, los dos puntos
    rojos intensos de la foto que formen un par."""
    r, g, b = foto.split()
    exceso = ImageChops.subtract(r, ImageChops.lighter(g, b))
    dentro = figura.point(lambda v: 255 if v > 100 else 0).filter(ImageFilter.MaxFilter(7))
    cerca = [
        s4.centro(m) for m in s4.manchas(s4.im_.acentos(comp).point(lambda v: 255 if v > 64 else 0))
    ]
    px = exceso.load()
    candidatos = []
    for m in s4.manchas(ImageChops.multiply(exceso.point(lambda v: 255 if v > 38 else 0), dentro)):
        x, y = s4.centro(m)
        pico = max(px[p] for p in m)
        if 3 <= len(m) <= 400 and (
            pico > 95
            if not cerca
            else any((x - a) ** 2 + (y - c) ** 2 < s4.CERCA**2 for a, c in cerca)
        ):
            candidatos.append((pico, (x, y)))
    candidatos.sort(reverse=True)
    out: list[tuple[float, float]] = []
    for _, (x, y) in candidatos:
        if not out or (18 < abs(x - out[0][0]) < 80 and abs(y - out[0][1]) < 28):
            out.append((x, y))
    return out[:2]


def devolver(jpg, foto, centros):
    mascara = Image.new("L", jpg.size, 0)
    d = ImageDraw.Draw(mascara)
    for x, y in centros:
        d.ellipse((x - RADIO, y - RADIO * 0.8, x + RADIO, y + RADIO * 0.8), 255)
    mascara = mascara.filter(ImageFilter.GaussianBlur(3))
    r, g, b = foto.split()
    rojo = ImageChops.subtract(r, ImageChops.lighter(g, b)).point(lambda v: min(255, int(v * 2.6)))
    luz = Image.merge("RGB", (rojo, rojo.point(lambda v: v // 9), rojo.point(lambda v: v // 11)))
    brillo = ImageEnhance.Brightness(luz.filter(ImageFilter.GaussianBlur(4))).enhance(0.9)
    encendida = ImageChops.screen(ImageChops.screen(jpg, luz), brillo)
    return Image.composite(encendida, jpg, mascara), mascara


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    hoja = Image.new("RGB", (1200, 1200))
    for k, c in enumerate(["fiel", "fiel_foto", "parecida_angulo", "parecida_pose"]):

        def leer(s, modo="RGB", c=c):
            return Image.open(T7 / f"{c}{s}").convert(modo).resize(s4.T)

        foto, jpg = leer("_foto.png"), leer(".jpg")
        cs = ojos(foto, leer("_comp.png"), leer("_alfa.png", "L"))
        out, mascara = devolver(jpg, foto, cs)
        afuera = ImageChops.multiply(
            ImageChops.difference(out, jpg).convert("L"), mascara.point(lambda v: 0 if v else 255)
        )
        assert afuera.getbbox() is None, "cambió algo afuera de los ojos"
        out.save(SALIDA / f"{c}.jpg", quality=95)
        print(c, [tuple(map(round, p)) for p in cs])
        x, y = cs[0]
        caja = (int(x) - 100, int(y) - 75, int(x) + 100, int(y) + 75)
        for i, im in enumerate([foto, jpg, out]):
            hoja.paste(im.crop(caja).resize((400, 300)), (i * 400, k * 300))
    hoja.save(SALIDA / "hoja.jpg", quality=92)
    w = Image.new("RGB", (1280, 1440))
    for k, c in enumerate(["fiel", "fiel_foto", "parecida_angulo", "parecida_pose"]):
        for i, f in enumerate([SALIDA / f"{c}.jpg", T7 / f"{c}.jpg"]):
            w.paste(Image.open(f).resize((640, 360)), (i * 640, k * 360))
    w.save(SALIDA / "enteras.jpg", quality=92)


if __name__ == "__main__":
    main()
