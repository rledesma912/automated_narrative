# ruff: noqa: N803, N806  (spike: C y D son la carpeta de salida)
"""Spec-890 §9, ronda 6+: la base es H4 (Klein, lo que gustó). Un cambio por ronda contra H4.

Ronda 6: el mismo pedido y las mismas semillas que H4; el storyboard sin las partes de la criatura que
quedan detrás de lo que tapa (zonas de la ronda 3, elegidas por la IA desde su texto), SIN pintar
sombra: el boceto del lugar queda como lo dibujó ella.
"""

import asyncio
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).parent))
import c2_capas_klein  # noqa: E402
from h_storyboard import KLEIN, OUT, PROD, WF  # noqa: E402
from que_tapa import mascara, zonas  # noqa: E402
from storyboard import silueta  # noqa: E402

from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402

TAM = (1280, 720)
# Ronda 7: lo tapado, «apenas como una sombra detrás de la tela» (su texto), con la causa física.
SOMBRA = (
    "Faint moonlight outside shines on the closed tent fabric, and the part of the creature's body "
    "hidden behind the cloth shows through it only as a soft dark silhouette on the thin fabric."
)
# Ronda 8: «moonlight» traía una luna que ella no dibujó.
SOMBRA_8 = SOMBRA.replace(
    "Faint moonlight outside shines", "A dim light from outside, behind the tent, shines"
)
PEDIDOS = {
    "r6": KLEIN,
    "r7": KLEIN.replace(" The creature: ", f" {SOMBRA} The creature: ", 1),
    "r8": KLEIN.replace(" The creature: ", f" {SOMBRA_8} The creature: ", 1),
}


async def main(ronda: str) -> None:
    C = OUT.parent / "juez" / ronda
    C.mkdir(parents=True, exist_ok=True)
    c2_capas_klein.C = C
    b = PROD / "bocetos"
    fig_b, esc_b = Image.open(b / "personaje.png"), Image.open(b / "escenario.png")
    et, _ = zonas(esc_b)
    zs = json.loads((OUT.parent / "juez" / "r3" / "zonas.json").read_text())
    delante = mascara(et, [z["numero"] for z in zs if z["delante"]], TAM)
    visible = ImageChops.subtract(silueta(fig_b, TAM), delante)
    sb = Image.composite(
        fig_b.convert("RGB").resize(TAM), esc_b.convert("RGB").resize(TAM), visible
    )
    sb_p = C / "storyboard.png"
    sb.save(sb_p)
    pedido = PEDIDOS[ronda]
    (C / "pedido.txt").write_text(pedido)
    c = ComfyClient(timeout=3600)
    filas: list = []
    for s in (11, 23):
        t0 = time.monotonic()
        p = await c.correr_video(
            "klein_ref",
            {"prompt": pedido, "semilla": s, "lora": 0.0},
            {"storyboard": sb_p, "criatura": OUT / "criatura.png"},
            C / f"klein_s{s}.png",
            WF,
        )
        c2_capas_klein.medir("klein", s, p, round(time.monotonic() - t0), filas)
    await c.liberar()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
