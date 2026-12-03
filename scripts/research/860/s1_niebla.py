"""Spec-860 S1: niebla que se ve (bancos claros, como humo), sobre el nivel 110.
 a = la pide el prompt y la composición trae los bancos (la hace la foto)
 b = la foto de S0 y los bancos puestos por Python detrás (y al pie) de la figura
 c = a + una capa suave de b"""

import asyncio
import os
import random
import runpy
import sqlite3
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arte import arte as cargar_arte
from src.infrastructure.adapters.comfy.client import ComfyClient

A = cargar_arte()
AQUI = Path(__file__).parent
S = AQUI / "salidas"
fuente = (AQUI / "s0_noche.py").read_text().replace("asyncio.run(main())", "")
ns: dict = {"__file__": str(AQUI / "s0_noche.py"), "__name__": "s0"}
exec(compile(fuente, "s0", "exec"), ns)

BANCOS = (
    "A real photograph at night. Thick pale mist drifts through the scene like smoke: dense rolling "
    "banks of white-grey mist hug the ground, swirl around the figure and the bottom of everything "
    "behind it, and long soft wisps float across at different distances, clearly visible, faintly "
    "lit, against the black night. "
)
EXTRA = {
    "coneja": " The carved pumpkin in her hands glows warm orange from a candle inside. The dark "
    "mansion rises out of a sea of pale rolling mist that covers the stairs and the path; "
    "its towers are almost black against the night sky.",
    "monte": " The room is dark at night. Pale mist pours in through the open window like smoke, "
    "spills over the windowsill, curls around the creature's arms and spreads in a low layer over "
    "the floor and the bed; outside the window, a wall of thick pale mist.",
}


def ruido(tam, celda, semilla, est=2.6):
    """Ruido suave y estirado a lo ancho (como un banco de niebla)."""
    r = random.Random(semilla)
    w, h = max(3, round(tam[0] / celda / est)), max(3, round(tam[1] / celda))
    im = Image.new("L", (w, h))
    im.putdata([r.randrange(256) for _ in range(w * h)])
    return im.resize(tam, Image.Resampling.BICUBIC)


def bancos(tam, semilla, interior=False):
    """Máscara 0–255 de la niebla: octavas de ruido deformadas, densa abajo, jirones arriba."""
    n = Image.new("L", tam)
    for celda, peso in ((170, 0.5), (85, 0.28), (40, 0.14), (18, 0.08)):
        o = ruido(tam, celda, semilla + celda)
        n = ImageChops.add(n, o.point(lambda v, p=peso: round(v * p)))
    n = n.point(lambda v: min(255, max(0, round((v - 95) * 2.6))))
    vert = Image.linear_gradient("L").resize(tam)
    peso = vert.point(
        lambda v: round(255 * min(1, (0.16 if not interior else 0.05) + max(0, (v / 255 - 0.38)) * 1.5))
    )
    piso = vert.point(lambda v: round(255 * max(0, v / 255 - 0.68) * 0.9))
    m = ImageChops.lighter(ImageChops.multiply(n, peso), ImageChops.multiply(n.point(lambda v: 90 + v // 2), piso))
    return m.filter(ImageFilter.GaussianBlur(4))


def poner(im, figura, semilla, fuerza, color, interior=False):
    """Los bancos detrás de la figura y una capa fina delante, al pie."""
    tam = im.size
    atras = bancos(tam, semilla, interior)
    duro = figura.convert("L").resize(tam).filter(ImageFilter.GaussianBlur(2))
    atras = ImageChops.multiply(atras, ImageOps.invert(duro))
    pie = Image.linear_gradient("L").resize(tam).point(lambda v: round(255 * max(0, v / 255 - 0.72) * 2.4))
    adel = ImageChops.multiply(ImageChops.multiply(bancos(tam, semilla + 500, interior), pie), duro)
    ac = im_.acentos(im)
    m = ImageChops.subtract(ImageChops.lighter(atras, adel), ac).point(lambda v: round(v * fuerza))
    return Image.composite(Image.new("RGB", tam, color), im, m)


async def main():
    comfy = ComfyClient()
    await comfy.liberar()
    db = sqlite3.connect("file:data/dev/stories.db?mode=ro", uri=True)
    for caso, c in ns["CASOS"].items():
        d = json.loads(db.execute("select data from thumbnail where story_id=?", (c["id"],)).fetchone()[0])
        base = Path("data/dev/miniaturas") / c["id"]
        bf = Image.open(base / "bocetos/personaje.png")
        f, alfa = im_.en_su_lugar(Image.open(base / "piezas/personaje.png").convert("RGBA"), bf, A)
        fondo = im_.lienzo(Image.open(base / "piezas/escenario.png"), A)
        inter = caso == "monte"

        def terminar(foto, fig, comp, nom, capa):
            a = A.model_copy(deep=True)
            a.luz.despegar.color = [round(v * 0.45) for v in A.luz.despegar.color]
            im = foto
            if inter:
                k = 1.0
                while ns["medir"](im)["media"] < 28 and k < 2.2:
                    k += 0.05
                    im = foto.point(lambda v: min(255, round(v * k)))
            im = im_.despegar(im, fig, a)
            if not c["clara"]:
                im = im_.mate(im, fig, A)
            im = im_.sin_calidos_afuera(im, fig)
            if capa:
                im = poner(im, fig, 7, capa, (150, 156, 162), inter)
            if c["halloween"]:
                im = ns["halloween"](im, fig)
            else:
                im = im_.colorear_en_su_lugar(im, fig, foto, comp, "desaturado", "gris_azul", True, True, A)
            im.save(S / f"{nom}.jpg", quality=90)
            print(nom, ns["medir"](im), flush=True)

        for clave, sem in (("fiel", 22), ("fiel_foto", 22 if caso == "coneja" else 11)):
            n0 = f"{caso}_g110_{clave}_s{sem}"
            foto0 = im_.lienzo(Image.open(S / f"{n0}_foto.png").convert("RGB"), A)
            comp0 = Image.open(S / f"{n0}_comp.png").convert("RGB")
            fig0 = im_.figura_o_composicion(Image.open(S / f"{n0}_fig.png").convert("L").resize(foto0.size), alfa, A)
            terminar(foto0, fig0, comp0, f"n_{caso}_{clave}_b", 0.85)
            if os.environ.get("SOLO_B"):
                continue
            comp = poner(ns["componer"](fondo, f, alfa, 110, c["clara"]), alfa, 7, 0.9, (165, 170, 175), inter)
            cp = S / f"n_{caso}_{clave}_comp.png"
            comp.save(cp)
            cambio, fuerza = A.foto(clave)
            foto = await comfy.correr(
                "foto_controlnet",
                {"prompt": BANCOS + d["texts"]["fotos"][clave] + EXTRA[caso], "semilla": sem,
                 "cambio": cambio, "fuerza": fuerza},
                {"imagen": cp, "guia": S / f"{caso}_guia.png"}, S / f"n_{caso}_{clave}_foto.png")
            cruda = im_.lienzo(Image.open(foto).convert("RGB"), A)
            masc = await comfy.correr("recortar", {}, {"imagen": foto}, S / f"n_{caso}_{clave}_fig.png")
            fig = im_.figura_o_composicion(Image.open(masc).convert("L").resize(cruda.size), alfa, A)
            terminar(cruda, fig, comp, f"n_{caso}_{clave}_a", 0)
            terminar(cruda, fig, comp, f"n_{caso}_{clave}_c", 0.45)
    await comfy.liberar()


asyncio.run(main())
