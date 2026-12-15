"""Spec-890 C3: la oclusión de Yael en píxeles. «Se ve su cabeza y parte del torso; el resto del cuerpo
queda oculto como una sombra detrás de la tela.»

- klein_tapado: Klein con el storyboard tapado (la criatura entera solo en la abertura; sobre la tela
  cerrada, su sombra) + la criatura real.
- capas_tapado (sin GPU): el lugar de Qwen (C1) + la criatura de Klein (C2b) solo en la abertura, y su
  sombra oscureciendo la tela.
"""

import asyncio
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).parent))
import c2_capas_klein  # noqa: E402
from c2_capas_klein import SOLA, TAM  # noqa: E402
from h_storyboard import FOTO, OUT, PDV, PROD, WF, t  # noqa: E402
from storyboard import storyboard_tapado  # noqa: E402

from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402

C = OUT.parent / "c3"
c2_capas_klein.C = C  # medir() guarda ahí
TAPADO = (
    f"A realistic photograph of the scene drawn in the first image, with the same composition, framing "
    f"and camera position. {PDV} Only the left part of the tent entrance is open; the right part is "
    f"closed tent fabric. The creature from the second image leans in through the open part: only its "
    f"skull head with antlers and part of its torso are visible in the opening. The rest of its body is "
    f"behind the closed tent wall, hidden by the fabric, seen only as a dark blurred shadow through the "
    f"thin cloth, exactly as in the first image. The creature: {t['personaje']} {SOLA} {FOTO}"
)


async def main() -> None:
    C.mkdir(parents=True, exist_ok=True)
    b = PROD / "bocetos"
    sb, visible, tapado = storyboard_tapado(
        Image.open(b / "personaje.png"), Image.open(b / "escenario.png")
    )
    sb_png = C / "storyboard_tapado.png"
    sb.save(sb_png)
    filas: list = []
    medir = c2_capas_klein.medir
    # capas sin GPU
    vis = visible.filter(ImageFilter.GaussianBlur(3))
    sombra = tapado.filter(ImageFilter.GaussianBlur(14))
    for s in (11, 23):
        lugar = Image.open(OUT.parent / "c1" / f"lugar_s{s}.png").convert("RGB").resize(TAM)
        cri = Image.open(OUT.parent / "c2" / f"qcriatura_s{s}.png").convert("RGB").resize(TAM)
        oscura = lugar.point(lambda v: int(v * 0.5))
        im = Image.composite(oscura, lugar, sombra)
        im = Image.composite(cri, im, vis)
        p = C / f"capas_tapado_s{s}.png"
        im.save(p)
        medir("capas_tapado", s, p, 0, filas)
    c = ComfyClient(timeout=3600)
    for s in (11, 23):
        t0 = time.monotonic()
        p = await c.correr_video(
            "klein_ref",
            {"prompt": TAPADO, "semilla": s, "lora": 0.0},
            {"storyboard": sb_png, "criatura": OUT / "criatura.png"},
            C / f"klein_tapado_s{s}.png",
            WF,
        )
        medir("klein_tapado", s, p, round(time.monotonic() - t0), filas)
    await c.liberar()
    (C / "medidas.json").write_text(json.dumps(filas, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
