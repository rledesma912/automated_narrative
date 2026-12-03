"""Spec-860 S0b: el piso de brillo, solo Python, sobre las fotos de S0 de «El monte prohibido».
Multiplica (los negros quedan negros) hasta brillo medio 28, con tope 2,2."""
from pathlib import Path

from PIL import Image

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arte import arte as cargar_arte

A = cargar_arte()
S = Path(__file__).parent / "salidas"


def media(im):
    h = im.convert("L").histogram()
    return sum(i * x for i, x in enumerate(h)) / sum(h)


def aclarar(im, meta=28, tope=2.2):
    k = 1.0
    out = im
    while media(out) < meta and k < tope:
        k += 0.05
        out = im.point(lambda v: min(255, round(v * k)))
    return out, k


for gris in (85, 110):
    for clave in ("fiel", "fiel_foto"):
        for s in (11, 22):
            n = f"monte_g{gris}_{clave}_s{s}"
            foto = im_.lienzo(Image.open(S / f"{n}_foto.png").convert("RGB"), A)
            comp = Image.open(S / f"{n}_comp.png").convert("RGB")
            ref = im_.lienzo_rgba(Image.open("data/dev/miniaturas/7c1518a2-4091-467a-8837-5b645e00000d/piezas/personaje.png"), A).getchannel("A")
            fig = im_.figura_o_composicion(Image.open(S / f"{n}_fig.png").convert("L").resize(foto.size), ref, A)
            a = A.model_copy(deep=True)
            a.luz.despegar.color = [round(v * 0.45) for v in A.luz.despegar.color]
            luz, k = aclarar(foto)
            fin = im_.sin_calidos_afuera(im_.mate(im_.despegar(luz, fig, a), fig, A), fig)
            fin = im_.colorear_en_su_lugar(fin, fig, foto, comp, "desaturado", "gris_azul", True, True, A)
            h = fin.convert("L").histogram()
            fin.save(S / f"{n}_piso.jpg", quality=90)
            print(n, round(k, 2), round(media(fin)), round(100 * sum(h[:40]) / sum(h)))
