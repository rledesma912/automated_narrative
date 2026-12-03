"""Spec-840 S6: las manchas naranjas de la tanda 7 (congelada), con los ojos de S5.

El color respeta las luces cálidas dentro de la figura: deja así el pelo rojizo que inventó la
foto. Acá, dentro de la figura, lo cálido lejos de los ojos pasa a gris ANTES del color, así toma
el azul del resto. Si la historia trae una luz cálida de verdad (una vela, una calabaza), esto la
apagaría: al pasarlo al flujo hay que respetarla.
Uso: PYTHONPATH=.:scripts/research/840 uv run python scripts/research/840/s6_manchas_tanda7.py
"""

from pathlib import Path

import s4_ojos as s4
import s5_ojos_tanda7 as s5
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageStat

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arte import arte

SALIDA = Path(__file__).parent / "salidas" / "s6"
CLAVES = ["fiel", "fiel_foto", "parecida_angulo", "parecida_pose"]


def sin_manchas(im: Image.Image, centros: list) -> Image.Image:
    ojos = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(ojos)
    for x, y in centros:
        d.ellipse((x - 12, y - 12, x + 12, y + 12), 255)
    calido = ImageChops.multiply(im_.acentos(im), ImageOps.invert(ojos))
    calido = calido.point(lambda v: 255 if v > 8 else 0).filter(ImageFilter.MaxFilter(13))
    calido = ImageChops.multiply(calido, ImageOps.invert(ojos)).filter(ImageFilter.GaussianBlur(4))
    return Image.composite(ImageOps.grayscale(im).convert("RGB"), im, calido)


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    a = arte()
    hoja = Image.new("RGB", (1200, 1440))
    for k, c in enumerate(CLAVES):

        def leer(s, modo="RGB", c=c):
            return Image.open(s5.T7 / f"{c}{s}").convert(modo).resize(s4.T)

        foto, jpg, fig, base = (
            leer("_foto.png"),
            leer(".jpg"),
            leer("_alfa.png", "L"),
            leer("_sin_color.png"),
        )
        cs = s5.ojos(foto, leer("_comp.png"), fig)
        igual = im_.colorear(base, fig, "desaturado", "gris_azul", a)
        dif = ImageStat.Stat(ImageChops.difference(igual, jpg)).mean
        limpia = im_.colorear(sin_manchas(base, cs), fig, "desaturado", "gris_azul", a)
        cambio = (
            ImageChops.difference(limpia, igual).convert("L").point(lambda v: 255 if v > 4 else 0)
        )
        # solo se cambia donde había mancha: el resto es la tanda 7 tal cual
        if cambio.getbbox():
            m = cambio.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(3))
            limpia = Image.composite(limpia, jpg, m)
        else:
            limpia = jpg
        out, _ = s5.devolver(limpia, foto, cs)
        out.save(SALIDA / f"{c}.jpg", quality=95)
        print(
            c,
            "rehacer el color, diferencia media",
            [round(x, 2) for x in dif],
            "| pixeles cambiados",
            cambio.histogram()[255],
            cambio.getbbox(),
        )
        caja = (60, 60, 560, 660)
        ojos5 = Image.open(s5.SALIDA / f"{c}.jpg")
        for i, im in enumerate([foto, ojos5, out]):
            hoja.paste(im.crop(caja).resize((300, 360)), (i * 300, k * 360))
        hoja.paste(cambio.crop(caja).resize((300, 360)).convert("RGB"), (900, k * 360))
    hoja.save(SALIDA / "hoja.jpg", quality=92)


if __name__ == "__main__":
    main()
