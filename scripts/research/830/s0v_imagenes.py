"""Spike del intro (pedido 2026-12-03): la cripta temporal (Z-Image local) y la Calabaza definida encima."""
import asyncio
from pathlib import Path
from PIL import Image
from src.infrastructure.adapters.comfy.client import ComfyClient

S = Path(__file__).parent / "salidas/s0v"
LAM = Path("scripts/research/790/insumos/calabaza/diseno_definido_2026-11-30.jpg")
CRIPTA = (
    "A real cinematic wide photograph of the inside of an ancient stone crypt at night: vaulted "
    "stone arches receding into black, old tombs along the walls, many lit candles on ledges with warm "
    "orange light, a faint violet glow deep in the back, low pale mist drifting over the flagstone "
    "floor, empty center. Very dark, high contrast, 35mm lens, film grain, real photograph."
)


async def main():
    c = ComfyClient()
    await c.liberar()
    gris = S / "base.png"
    Image.effect_noise((1344, 768), 60).convert("RGB").point(lambda v: v // 3).save(gris)
    for s in (11, 22, 33):
        if not (S / f"cripta_{s}.png").exists():
            await c.correr("foto_img2img", {"prompt": CRIPTA, "semilla": s, "cambio": 1.0}, {"imagen": gris}, S / f"cripta_{s}.png")
    lam = Image.open(LAM).convert("RGB")
    fig = S / "figura.png"
    lam.crop((0, 0, 640, 720)).resize((1280, 1440), Image.Resampling.LANCZOS).save(fig)
    await c.correr("recortar", {}, {"imagen": fig}, S / "figura_m.png")
    await c.liberar()


asyncio.run(main())
