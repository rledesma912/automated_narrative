"""Spec-840 S4: ¿en qué paso se pierden los ojos rojos? Pixeles rojos por paso (1280×720)."""

from pathlib import Path

from PIL import Image, ImageChops

S = Path(__file__).parent / "salidas" / "s3"


def rojo(ruta):
    r, g, b = Image.open(ruta).convert("RGB").resize((1280, 720)).split()
    m = ImageChops.subtract(r, ImageChops.lighter(g, b)).point(lambda v: 255 if v > 50 else 0)
    return m.histogram()[255], m.getbbox()


for lado in "ab":
    for k in ("fiel", "fiel_foto", "parecida_angulo", "parecida_pose"):
        for paso in ("comp.png", "foto.png", "control.png", "sin_color.png"):
            print(lado, k, paso, *rojo(S / lado / "tanda_1" / f"{k}_{paso}"))
        print(lado, k, "jpg", *rojo(S / lado / "tanda_1" / f"{k}.jpg"))
