"""Spec-890 §7.7, C1: el flujo controlado por capas, sobre «Los excursionistas».

1. El lugar vacío desde su boceto, con el punto de vista (Qwen-Edit + Anything2Real; el boceto va
   como imagen 1 y 2).
2. La criatura: sobre el lugar, su criatura dibujada en su silueta (el storyboard con el lugar ya
   real) → Qwen-Edit la cambia por la criatura real (imagen 2). Python deja el cambio SOLO dentro de
   su silueta (un poco agrandada y suavizada): afuera, el lugar queda igual (la máscara manda).
3. Armonizar: Z-Image con sus líneas de guía, poco cambio.
4. El color del canal.

Uso (host): COMFY_URL=http://localhost:8188 PYTHONPATH=. uv run python scripts/research/890/c1_capas.py
"""

import asyncio
import json
import sys
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

sys.path.insert(0, str(Path(__file__).parent))
from h_storyboard import (  # noqa: E402
    FOTO,
    OUT,
    PDV,
    PROD,
    WF,
    WF_APP,
    ZFOTO,
    color,
    composicion,
    nitidez,
    t,
)
from storyboard import silueta  # noqa: E402

from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402

C = OUT.parent / "c1"
TAM = (1280, 720)
LUGAR = (
    f"Change picture 1 to a realistic photograph of the same place, empty, same framing and camera "
    f"position. {PDV} {t['escenario']} {FOTO}"
)
CRIATURA = (
    f"Replace the drawn creature in picture 1 with the real creature from picture 2, in the same "
    f"position, the same pose and the same size. {t['accion']} Keep the creature exactly as in "
    f"picture 2: {t['personaje']} Keep everything around the creature exactly as it is in picture 1. {FOTO}"
)


async def main() -> None:
    C.mkdir(parents=True, exist_ok=True)
    b = PROD / "bocetos"
    fig_b, esc_b = Image.open(b / "personaje.png"), Image.open(b / "escenario.png")
    esc_png = C / "boceto_lugar.png"
    esc_b.convert("RGB").resize(TAM).save(esc_png)
    guia_png = OUT / "guia_bocetos.png"
    guia = Image.open(guia_png)
    criatura = OUT / "criatura.png"
    c = ComfyClient(timeout=3600)
    filas = []
    for s in (11, 23):
        # 1. el lugar
        lugar = await c.correr_video(
            "qwen_storyboard",
            {"prompt": LUGAR, "semilla": s, "lora": 0.8},
            {"storyboard": esc_png, "criatura": esc_png},
            C / f"lugar_s{s}.png",
            WF,
        )
        lugar_im = Image.open(lugar).convert("RGB").resize(TAM)
        # 2. la criatura dibujada sobre el lugar real → la real, solo dentro de su silueta
        m = silueta(fig_b, TAM)
        sb = Image.composite(fig_b.convert("RGB").resize(TAM), lugar_im, m)
        sb_png = C / f"lugar_con_dibujo_s{s}.png"
        sb.save(sb_png)
        cruda = await c.correr_video(
            "qwen_storyboard",
            {"prompt": CRIATURA, "semilla": s, "lora": 0.5},
            {"storyboard": sb_png, "criatura": criatura},
            C / f"criatura_s{s}.png",
            WF,
        )
        dentro = m.filter(ImageFilter.MaxFilter(31)).filter(ImageFilter.GaussianBlur(12))
        capas = Image.composite(Image.open(cruda).convert("RGB").resize(TAM), lugar_im, dentro)
        capas_png = C / f"capas_s{s}.png"
        capas.save(capas_png)
        # 3. armonizar
        arm = await c.correr_video(
            "foto_controlnet",
            {"prompt": ZFOTO, "semilla": s, "cambio": 0.3, "fuerza": 0.4},
            {"imagen": capas_png, "guia": guia_png},
            C / f"armonizada_s{s}.png",
            WF_APP,
        )
        for etiqueta, p in (("c1_capas", capas_png), ("c1_armonizada", arm)):
            jpg = color(p, C / f"{etiqueta}_s{s}.jpg")
            fila = {
                "variante": etiqueta,
                "semilla": s,
                "nitidez": round(nitidez(jpg)),
                "composicion": composicion(jpg, guia),
                "brillo": round(ImageStat.Stat(ImageOps.grayscale(Image.open(jpg))).mean[0]),
            }
            print(fila, flush=True)
            filas.append(fila)
    await c.liberar()
    (C / "medidas.json").write_text(json.dumps(filas, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
