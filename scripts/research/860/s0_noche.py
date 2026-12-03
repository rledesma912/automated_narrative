"""Spec-860 S0: siempre de noche y con niebla. Reusa las piezas y los prompts de la tanda 1; no
toca src/ ni config/. Uso: set -a; . ./.env; set +a; PYTHONPATH=. COMFY_URL=http://localhost:8188
uv run python scripts/research/860/s0_noche.py"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arte import arte as cargar_arte
from src.infrastructure.adapters.comfy.client import ComfyClient

A = cargar_arte()
SALIDA = Path(__file__).parent / "salidas"
NOCHE = (
    "A real, underexposed photograph taken in the dead of night, very low light, thick dark grey "
    "fog. The sky is black, the background sinks into deep shadow and fog, the shapes far away are "
    "barely visible. "
)
CASOS = {
    "coneja": {
        "id": "15c4ead7-aa0f-4f35-9e1a-31bb007f8524",
        "clara": True,
        "halloween": True,
        "extra": " The carved pumpkin in her hands is lit by a candle inside: it glows warm orange, "
        "the only light, and that glow faintly reaches her hands, her dress and the mask. "
        "The house behind is a nearly black shape in the night fog, its windows dark.",
    },
    "monte": {
        "id": "7c1518a2-4091-467a-8837-5b645e00000d",
        "clara": False,
        "halloween": False,
        "extra": " The room is dark; through the window, the night and a dim grey fog, the only "
        "faint light.",
    },
}


def niebla(fondo: Image.Image, gris: int) -> Image.Image:
    """La forma de la niebla de hoy, pero gris y sin estirar los claros de lo demás."""
    n = A.luz.niebla
    forma = ImageOps.autocontrast(fondo.convert("L"), cutoff=1)
    w, h = forma.size
    vert = Image.linear_gradient("L").resize((w, h)).point(
        lambda v: round(255 * max(n.piso_abajo, min(1.0, 1.25 - (v / 255) ** 2 * 1.3)))
    )
    lejos = forma.filter(ImageFilter.GaussianBlur(n.difuminado)).point(
        lambda v: round(255 * min(1.0, max(0.0, (v - n.desde) / n.rango)))
    )
    m = ImageChops.multiply(vert, lejos).point(lambda v: round(v * n.fuerza))
    base = forma.point(lambda v: round(v * 0.30))
    return Image.composite(Image.new("L", (w, h), gris), base, m).convert("RGB")


def componer(fondo, f, alfa, gris, clara):
    base = niebla(fondo, gris)
    color = f.convert("RGB")
    fig = color.convert("L").point(lambda v: round(v * 0.55)).convert("RGB") if clara else None
    fig = fig or im_.silueta(color, A)
    if clara:  # la calabaza conserva su luz
        fig = Image.composite(color, fig, im_.acentos(color))
    comp = Image.composite(fig, base, alfa.filter(ImageFilter.GaussianBlur(1.5)))
    a = A.model_copy(deep=True)
    a.luz.halo.color = [min(255, gris + 25)] * 3
    return im_.con_halo(comp, alfa, im_.ojos(color, alfa, A), a)


def medir(im: Image.Image) -> dict:
    h = im.convert("L").histogram()
    n = sum(h)
    return {"media": round(sum(i * x for i, x in enumerate(h)) / n),
            "oscuro": round(100 * sum(h[:40]) / n), **im_.medir_luz(im)}


def anochecer(im: Image.Image) -> tuple[Image.Image, float]:
    """Solo oscurece: la curva más suave que llega a la meta. Los acentos cálidos quedan."""
    ac = im_.acentos(im)
    g = 1.0
    while True:
        out = Image.composite(im, im.point(lambda v: round(255 * (v / 255) ** g)), ac)
        m = medir(out)
        if (m["media"] <= 38 and m["oscuro"] >= 65) or g >= 2.6:
            return out, round(g, 1)
        g += 0.1


def halloween(im: Image.Image, figura: Image.Image) -> Image.Image:
    """P1: todo gris; el naranja sale solo de la calabaza y de lo que ella alumbra."""
    gris = ImageOps.grayscale(im).convert("RGB")
    ac = ImageChops.multiply(im_.acentos(im), figura.point(lambda v: 255 if v > 128 else 0))
    tibio = ImageOps.colorize(ImageOps.grayscale(im), black=(8, 3, 1), mid=(170, 84, 34),
                              white=(255, 214, 170))
    cerca = im_.dilatar(ac.point(lambda v: 255 if v > 64 else 0), 12).filter(
        ImageFilter.GaussianBlur(60)
    )
    cerca = ImageChops.multiply(cerca, figura).point(lambda v: round(v * 0.8))
    return Image.composite(im, Image.composite(tibio, gris, cerca), ac)


async def main() -> None:
    comfy = ComfyClient()
    await comfy.liberar()
    db = sqlite3.connect("file:data/dev/stories.db?mode=ro", uri=True)
    inf = {}
    filtro = os.environ.get("SOLO", "")
    for caso, c in CASOS.items():
        d = json.loads(db.execute("select data from thumbnail where story_id=?", (c["id"],)).fetchone()[0])
        base = Path("data/dev/miniaturas") / c["id"]
        bf, be = (Image.open(base / "bocetos" / f"{x}.png") for x in ("personaje", "escenario"))
        f, alfa = im_.en_su_lugar(Image.open(base / "piezas/personaje.png").convert("RGBA"), bf, A)
        fondo = im_.lienzo(Image.open(base / "piezas/escenario.png"), A)
        guia = SALIDA / f"{caso}_guia.png"
        im_.guia_bocetos(bf, be, A).save(guia)
        runs = [(g, k, s, c["clara"]) for g in (60, 85, 110) for k in ("fiel", "fiel_foto") for s in (11, 22)]
        if c["clara"]:
            runs += [(85, "fiel", 11, False), (85, "fiel_foto", 11, False)]
        for gris, clave, sem, clara in runs:
            nom = f"{caso}_g{gris}_{clave}_s{sem}" + ("" if clara or not c["clara"] else "_silueta")
            if filtro not in nom or (SALIDA / f"{nom}.jpg").exists():
                continue
            t0 = time.monotonic()
            comp_png = SALIDA / f"{nom}_comp.png"
            comp = componer(fondo, f, alfa, gris, clara)
            comp.save(comp_png)
            cambio, fuerza = A.foto(clave)
            foto = await comfy.correr(
                "foto_controlnet",
                {"prompt": NOCHE + d["texts"]["fotos"][clave] + c["extra"], "semilla": sem,
                 "cambio": cambio, "fuerza": fuerza},
                {"imagen": comp_png, "guia": guia}, SALIDA / f"{nom}_foto.png")
            cruda = im_.lienzo(Image.open(foto).convert("RGB"), A)
            masc = await comfy.correr("recortar", {}, {"imagen": foto}, SALIDA / f"{nom}_fig.png")
            fig = im_.figura_o_composicion(Image.open(masc).convert("L").resize(cruda.size), alfa, A)
            a = A.model_copy(deep=True)
            a.luz.despegar.color = [round(v * 0.45) for v in A.luz.despegar.color]
            fin = im_.despegar(cruda, fig, a)
            if not clara:
                fin = im_.mate(fin, fig, A)
            if clave == "fiel" and caso == "monte":
                fin = im_.devolver_ojos(fin, comp, fig, A, A.retoque.ojos_rojos.color)
            fin = im_.sin_calidos_afuera(fin, fig)
            fin, g = anochecer(fin)
            if c["halloween"]:
                fin = halloween(fin, fig)
            else:
                fin = im_.colorear_en_su_lugar(fin, fig, cruda, comp, "desaturado", "gris_azul",
                                               True, True, A)
            fin.save(SALIDA / f"{nom}.jpg", quality=90)
            inf[nom] = {"cruda": medir(cruda), "final": medir(fin), "curva": g,
                        "seg": round(time.monotonic() - t0)}
            print(nom, inf[nom], flush=True)
    await comfy.liberar()
    (SALIDA / f"informe{filtro}.json").write_text(json.dumps(inf, indent=1))


asyncio.run(main())
