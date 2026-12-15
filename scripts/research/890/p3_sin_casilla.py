"""Spec-890 P3: sin «Lo dibujé en el lugar» (Peter). Su boceto del personaje se recorta por su silueta y se
ubica en el boceto del lugar según las 4 plantillas (`ubicar`, como hoy); lo que tapa (P1) y la luz «Casi a
oscuras» (P2) como antes. Una semilla por plantilla. Salida: tmp/890/p3/."""

import asyncio
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).parent))
from h_storyboard import WF, nitidez  # noqa: E402
from p1_tapa import historias  # noqa: E402
from p2_luz import LUCES, PEDIDO, textos_de  # noqa: E402
from storyboard import silueta_general  # noqa: E402

from src.application.services.miniatura import imagen as im_  # noqa: E402
from src.application.services.miniatura.arte import arte  # noqa: E402
from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402

A = arte()
TAM = (A.lienzo.ancho, A.lienzo.alto)
OUT = Path("tmp/890/p3")


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    base, _ = historias()["peter"]
    t = textos_de("peter")
    lugar = json.loads(Path("tmp/890/p2/lugares.json").read_text())["peter"]
    fig_b = Image.open(base / "bocetos/personaje.png").convert("RGB").resize(TAM)
    esc_b = Image.open(base / "bocetos/escenario.png").convert("RGB").resize(TAM)
    fig_rgba = fig_b.copy()
    fig_rgba.putalpha(silueta_general(fig_b, TAM))
    delante = Image.open("tmp/890/p1_r1/peter/delante.png").convert("L").resize(TAM)
    fig = OUT / "figura.png"
    im_.sobre_gris(Image.open(base / "piezas/personaje.png").convert("RGBA")).save(fig)
    pedido = PEDIDO.format(
        lugar=lugar, luz=LUCES["oscuro"], accion=t["accion"], personaje=t["personaje"]
    )
    tanda = t["_tanda"]
    c = ComfyClient(timeout=3600)
    for nombre, p in A.plantillas.items():
        f = im_.figura_recortada(fig_rgba, p.recorte)
        f, pos = im_.ubicar(f, p, im_.apoyo(f), A)
        capa = Image.new("RGBA", TAM)
        capa.paste(f, pos, f)
        sil = capa.getchannel("A")
        visible = ImageChops.subtract(sil, delante)
        sb = Image.composite(capa.convert("RGB"), esc_b, visible)
        sb_p = OUT / f"storyboard_{nombre}.png"
        sb.save(sb_p)
        r = await c.correr_video(
            "klein_ref",
            {"prompt": pedido, "semilla": 11, "lora": 0.0},
            {"storyboard": sb_p, "criatura": fig},
            OUT / f"{nombre}.png",
            WF,
        )
        jpg = OUT / f"{nombre}.jpg"
        im_.colorear(
            Image.open(r).convert("RGB").resize(TAM), visible, tanda["color"], tanda["tone"], A
        ).save(jpg, quality=92)
        print(nombre, round(nitidez(jpg)), flush=True)
    await c.liberar()


if __name__ == "__main__":
    asyncio.run(main())
