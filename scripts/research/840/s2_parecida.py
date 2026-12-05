# ruff: noqa: N803, N806  (spike)
"""Spec-840 S2 (T3): «Parecida». Qwen-Edit 2511 con dos referencias (el escenario y el personaje
ya hechos) reimagina la escena con otra toma; después, la luz de la 820, la foto, el mate y el
color (el azul «más acentuado», D8).

Pedidos en `prompts/reimaginar_<variante>.txt`; la foto, `prompts/foto_parecida.txt` con la
escena de cada variante. El workflow de prueba está en `workflows/reimaginar_escena/` (no en
`config/`).

Uso: set -a; . ./.env; set +a; PYTHONPATH=. COMFY_URL=http://localhost:8188 \
       uv run python scripts/research/840/s2_parecida.py [--variantes angulo,pose,afuera] [--semillas 2]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

from PIL import Image

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arte import arte as cargar_arte
from src.infrastructure.adapters.comfy import client as client_mod
from src.infrastructure.adapters.comfy.client import ComfyClient

AQUI = Path(__file__).parent
CARPETA = Path("data/dev/miniaturas/7c1518a2-4091-467a-8837-5b645e00000d")
SALIDA = AQUI / "salidas" / "s2"
AZUL = ([[0, 8, 14], [52, 86, 108], [196, 226, 240]], 1.0)  # D8: «más acentuado»
ESCENAS = {
    "angulo": "Inside an old rural bedroom, seen from the far side of the bed, a gaunt horned "
    "creature climbs in through the window on the right: its head, ribbed chest and long arms "
    "lean in over the windowsill and its huge clawed hands hang down against the wall, the rest "
    "of its body outside behind the wall.",
    "pose": "Close view of a gaunt horned creature halfway through the open window of an old "
    "rural bedroom: one huge clawed hand grips the window frame, the other reaches into the "
    "room, its head lowered under the top of the window, the rest of its body outside behind "
    "the wall.",
    "afuera": "Seen from outside an isolated rural house in the misty mountain woodland, a gaunt "
    "horned creature crouches on the windowsill with its back toward us, leaning into the dim "
    "bedroom where a lamp glows, its long clawed arms reaching inside.",
}

_orig = client_mod.cargar_workflow


def _cargar(receta: str):
    if receta != "reimaginar_escena":
        return _orig(receta)
    antes = client_mod.WORKFLOWS
    client_mod.WORKFLOWS = AQUI / "workflows"
    try:
        return _orig(receta)
    finally:
        client_mod.WORKFLOWS = antes


client_mod.cargar_workflow = _cargar


def lineas(escena: Image.Image) -> Image.Image:
    """S2c: la escena de Qwen como un boceto: sus bordes, líneas blancas sobre negro (la guía
    que siguió bien la foto en las fieles)."""
    from PIL import ImageFilter, ImageOps

    g = ImageOps.autocontrast(escena.convert("L"), cutoff=1).filter(ImageFilter.GaussianBlur(1.5))
    b = g.filter(ImageFilter.FIND_EDGES)
    b = ImageOps.autocontrast(b, cutoff=2).point(lambda v: 255 if v > 70 else 0)
    return b.filter(ImageFilter.MaxFilter(3)).convert("RGB")


def sin_calidos_afuera(im: Image.Image, figura: Image.Image) -> Image.Image:
    """Las luces cálidas solo dentro de la figura (los ojos): afuera (la lámpara) van en gris,
    así el color no las respeta como acentos y no quedan manchas naranjas."""
    from PIL import ImageChops, ImageOps

    afuera = ImageChops.multiply(im_.acentos(im), ImageOps.invert(figura.convert("L")))
    return Image.composite(ImageOps.grayscale(im).convert("RGB"), im, im_.dilatar(afuera, 6))


async def main(
    variantes: list[str],
    semillas: int,
    cambio: float,
    reusar: bool = False,
    sin_luz: bool = False,
    como_boceto: bool = False,
) -> None:
    A = cargar_arte()
    SALIDA.mkdir(parents=True, exist_ok=True)
    pieza = Image.open(CARPETA / "piezas" / "personaje.png").convert("RGBA")
    plano = Image.new("RGBA", pieza.size, (128, 128, 128, 255))
    plano.alpha_composite(pieza)
    ref_personaje = SALIDA / "ref_personaje.png"
    plano.convert("RGB").save(ref_personaje)
    ref_escenario = CARPETA / "piezas" / "escenario.png"
    foto_base = (AQUI / "prompts" / "foto_parecida.txt").read_text(encoding="utf-8").strip()
    comfy = ComfyClient()
    informe = {}
    for v in variantes:
        pedido = (AQUI / "prompts" / f"reimaginar_{v}.txt").read_text(encoding="utf-8").strip()
        for s in range(semillas):
            clave, semilla = f"{v}_s{s + 1}", 8400 + 97 * s
            t0 = time.monotonic()
            qwen = SALIDA / f"{clave}_qwen.png"
            if not (reusar and qwen.exists()):
                qwen = await comfy.correr(
                    "reimaginar_escena",
                    {"prompt": pedido, "semilla": semilla},
                    {"escenario": ref_escenario, "personaje": ref_personaje},
                    qwen,
                )
            clave += "_sinluz" if sin_luz else ""
            clave += "_comoboceto" if como_boceto else ""
            t_qwen = round(time.monotonic() - t0, 1)
            escena = im_.lienzo(Image.open(qwen), A)
            escena_png = SALIDA / f"{clave}_escena.png"
            escena.save(escena_png)
            m = await comfy.correr(
                "recortar", {}, {"imagen": escena_png}, SALIDA / f"{clave}_m.png"
            )
            alfa = Image.open(m).convert("L").resize(escena.size)
            f = escena.convert("RGBA")
            f.putalpha(alfa)
            # S2b: sin la luz de la 820 (silueta + halo + niebla): la escena de Qwen ya trae la
            # luz de la ventana y la silueta le borraba los ojos y la pared
            comp = escena if sin_luz else im_.componer_con_luz(escena, f, (0, 0), alfa, A)
            comp_png = SALIDA / f"{clave}_comp.png"
            comp.save(comp_png)
            if como_boceto:
                guia_png = SALIDA / f"{clave}_guia.png"
                lineas(escena).save(guia_png)
                m_ = A.modos["respeta"]
                foto = await comfy.correr(
                    "foto_controlnet",
                    {
                        "prompt": foto_base.replace("{escena}", ESCENAS[v]),
                        "semilla": semilla,
                        "cambio": m_.cambio,
                        "fuerza": m_.fuerza,
                    },
                    {"imagen": comp_png, "guia": guia_png},
                    SALIDA / f"{clave}_foto.png",
                )
            else:
                foto = await comfy.correr(
                    "foto_img2img",
                    {
                        "prompt": foto_base.replace("{escena}", ESCENAS[v]),
                        "semilla": semilla,
                        "cambio": cambio,
                    },
                    {"imagen": comp_png},
                    SALIDA / f"{clave}_foto.png",
                )
            control = im_.controlar_luz(Image.open(foto).convert("RGB"), A)
            control_png = SALIDA / f"{clave}_control.png"
            control.save(control_png)
            mf = await comfy.correr(
                "recortar", {}, {"imagen": control_png}, SALIDA / f"{clave}_figura.png"
            )
            fig = Image.open(mf).convert("L").resize(control.size)
            final = im_.mate(im_.despegar(control, fig, A), fig, A)
            final = im_.devolver_ojos(final, comp if como_boceto else escena, fig, A)
            if como_boceto:
                final = sin_calidos_afuera(final, fig)
            jpg = SALIDA / f"{clave}.jpg"
            im_.entonar(im_.desaturar(final, A.color.tope_desaturado), *AZUL).save(jpg, quality=90)
            informe[clave] = {
                "segundos_qwen": t_qwen,
                "segundos": round(time.monotonic() - t0, 1),
                "ojos": im_.contar_ojos(Image.open(jpg)),
                "luz": im_.medir_luz(Image.open(jpg)),
            }
            print(clave, json.dumps(informe[clave]), flush=True)
    await comfy.liberar()
    (
        SALIDA / f"informe{'_sinluz' if sin_luz else ''}{'_comoboceto' if como_boceto else ''}.json"
    ).write_text(json.dumps(informe, indent=1), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--variantes", default="angulo,pose,afuera")
    ap.add_argument("--semillas", type=int, default=2)
    ap.add_argument("--cambio", type=float, default=0.5)
    ap.add_argument("--reusar", action="store_true", help="usa los *_qwen.png que ya están")
    ap.add_argument("--sin-luz", action="store_true")
    ap.add_argument("--como-boceto", action="store_true", help="S2c: el camino de las fieles")
    a = ap.parse_args()
    asyncio.run(
        main(a.variantes.split(","), a.semillas, a.cambio, a.reusar, a.sin_luz, a.como_boceto)
    )
