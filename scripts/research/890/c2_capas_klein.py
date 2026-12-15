"""Spec-890 §7.7, C2: las capas con FLUX.2 Klein 4B (lo que marcaron «Me gusta» en el tablero).

1. El lugar vacío: Klein con el boceto del lugar como referencia (las dos referencias = el boceto).
2. La criatura: sobre ese lugar, su criatura dibujada en su silueta → Klein con la criatura real
   (referencia 2). Python deja el cambio SOLO dentro de la silueta agrandada y suavizada.
3. Sin la pasada de Z-Image (en C1 bajaba la nitidez). El color del canal.
Además, el storyboard con Klein (H4) con el pedido corregido: la mano es la de la criatura.

Uso (host): COMFY_URL=http://localhost:8188 PYTHONPATH=. uv run python scripts/research/890/c2_capas_klein.py
"""

import asyncio
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

sys.path.insert(0, str(Path(__file__).parent))
from h_storyboard import FOTO, OUT, PDV, PROD, WF, color, nitidez, t  # noqa: E402
from storyboard import silueta  # noqa: E402

from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402

C = OUT.parent / "c2"
TAM = (1280, 720)
SOLA = "The creature is alone: there are no people and no human hands anywhere in the image."
ACCION = (
    "The creature is entering the tent: with its own long clawed hand it pulls back the fabric flap, "
    "while its skull head and upper body lean into the opening; the rest of its body stays outside, "
    "a dark shape behind the cloth."
)
LUGAR = (
    f"A realistic photograph of the place drawn in the first image, empty, with the same composition, "
    f"framing and camera position. {PDV} {t['escenario']} Nobody is in the scene. {FOTO}"
)
CRIATURA = (
    f"A realistic photograph of the first image: keep the place exactly as it is, same framing and "
    f"camera position. The drawn creature in the first image becomes the real creature from the second "
    f"image, in the same position, the same pose and the same size. {ACCION} The creature: "
    f"{t['personaje']} {SOLA} {FOTO}"
)
STORYBOARD = (
    f"A realistic photograph of the scene drawn in the first image, with the same composition, framing "
    f"and camera position. {PDV} The creature from the second image is exactly where and how it is "
    f"drawn in the first image, same size, same pose. {ACCION} The creature: {t['personaje']} {SOLA} {FOTO}"
)


def medir(etiqueta: str, s: int, png: Path, seg: int, filas: list) -> None:
    jpg = color(png, C / f"{etiqueta}_s{s}.jpg")
    fila = {
        "variante": etiqueta,
        "semilla": s,
        "seg": seg,
        "nitidez": round(nitidez(jpg)),
        "brillo": round(ImageStat.Stat(ImageOps.grayscale(Image.open(jpg))).mean[0]),
    }
    print(fila, flush=True)
    filas.append(fila)


async def main() -> None:
    C.mkdir(parents=True, exist_ok=True)
    b = PROD / "bocetos"
    fig_b, esc_b = Image.open(b / "personaje.png"), Image.open(b / "escenario.png")
    esc_png = C / "boceto_lugar.png"
    esc_b.convert("RGB").resize(TAM).save(esc_png)
    criatura = OUT / "criatura.png"
    sb_png = OUT / "storyboard.png"
    m = silueta(fig_b, TAM)
    dentro = m.filter(ImageFilter.MaxFilter(31)).filter(ImageFilter.GaussianBlur(12))
    c = ComfyClient(timeout=3600)
    filas: list = []
    for s in (11, 23):
        # el storyboard de Klein con el pedido corregido (la mano)
        t0 = time.monotonic()
        p = await c.correr_video(
            "klein_ref",
            {"prompt": STORYBOARD, "semilla": s, "lora": 0.0},
            {"storyboard": sb_png, "criatura": criatura},
            C / f"klein_storyboard_s{s}.png",
            WF,
        )
        medir("klein_storyboard", s, p, round(time.monotonic() - t0), filas)
        # 1. el lugar vacío
        t0 = time.monotonic()
        lugar = await c.correr_video(
            "klein_ref",
            {"prompt": LUGAR, "semilla": s, "lora": 0.0},
            {"storyboard": esc_png, "criatura": esc_png},
            C / f"lugar_s{s}.png",
            WF,
        )
        seg_lugar = round(time.monotonic() - t0)
        lugar_im = Image.open(lugar).convert("RGB").resize(TAM)
        medir("klein_lugar", s, lugar, seg_lugar, filas)
        # 2. la criatura dibujada sobre el lugar real → la real, solo dentro de la silueta
        sb = Image.composite(fig_b.convert("RGB").resize(TAM), lugar_im, m)
        sb_s = C / f"lugar_con_dibujo_s{s}.png"
        sb.save(sb_s)
        t0 = time.monotonic()
        cruda = await c.correr_video(
            "klein_ref",
            {"prompt": CRIATURA, "semilla": s, "lora": 0.0},
            {"storyboard": sb_s, "criatura": criatura},
            C / f"criatura_s{s}.png",
            WF,
        )
        seg = seg_lugar + round(time.monotonic() - t0)
        medir("klein_criatura_entera", s, cruda, seg, filas)
        capas = Image.composite(Image.open(cruda).convert("RGB").resize(TAM), lugar_im, dentro)
        capas_png = C / f"capas_s{s}.png"
        capas.save(capas_png)
        medir("klein_capas", s, capas_png, seg, filas)
    await c.liberar()
    (C / "medidas.json").write_text(json.dumps(filas, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
