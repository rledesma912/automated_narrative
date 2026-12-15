"""Spec-890 C2b: el lugar vacío de Qwen (C1, sin líneas de tinta) + la criatura de Klein (C2) por máscara."""

import asyncio
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).parent))
from c2_capas_klein import CRIATURA, TAM, C, medir  # noqa: E402
from h_storyboard import OUT, PROD, WF  # noqa: E402
from storyboard import silueta  # noqa: E402

from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402


async def main() -> None:
    fig_b = Image.open(PROD / "bocetos" / "personaje.png")
    m = silueta(fig_b, TAM)
    dentro = m.filter(ImageFilter.MaxFilter(31)).filter(ImageFilter.GaussianBlur(12))
    c = ComfyClient(timeout=3600)
    filas: list = []
    for s in (11, 23):
        lugar_im = Image.open(OUT.parent / "c1" / f"lugar_s{s}.png").convert("RGB").resize(TAM)
        sb_s = C / f"qlugar_con_dibujo_s{s}.png"
        Image.composite(fig_b.convert("RGB").resize(TAM), lugar_im, m).save(sb_s)
        t0 = time.monotonic()
        cruda = await c.correr_video(
            "klein_ref",
            {"prompt": CRIATURA, "semilla": s, "lora": 0.0},
            {"storyboard": sb_s, "criatura": OUT / "criatura.png"},
            C / f"qcriatura_s{s}.png",
            WF,
        )
        capas_png = C / f"qcapas_s{s}.png"
        Image.composite(Image.open(cruda).convert("RGB").resize(TAM), lugar_im, dentro).save(
            capas_png
        )
        medir("qwen_lugar_klein_capas", s, capas_png, round(time.monotonic() - t0), filas)
    await c.liberar()
    (C / "medidas_b.json").write_text(json.dumps(filas, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
