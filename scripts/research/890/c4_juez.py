# ruff: noqa: N803, N806  (spike: C y D son la carpeta de salida)
"""Spec-890 §9: rondas con juez. Ronda 1 = lo que tapa sale del texto de Yael (la IA elige las zonas
del boceto que quedan delante); el pedido de la foto, de sus textos (sin «desde adentro» escrito a mano).

Uso (host): set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 PYTHONPATH=. \
  uv run python scripts/research/890/c4_juez.py <ronda>
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import c2_capas_klein  # noqa: E402
from c2_capas_klein import SOLA  # noqa: E402
from h_storyboard import FOTO, OUT, PROD, WF, t  # noqa: E402
from que_tapa import mascara, que_tapa  # noqa: E402
from storyboard import silueta, storyboard, storyboard_con  # noqa: E402

from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402
from src.infrastructure.factories import LLMFactory  # noqa: E402
from src.presentation.thumbnail_jobs import liberar_llm  # noqa: E402

TAM = (1280, 720)
ENTRADA = json.loads(Path("tmp/890/prod_thumbnail.json").read_text())["input"]
PEDIDO = (
    "{lugar} A realistic photograph of the scene drawn in the first image, with the same composition, framing "
    "and camera position. The creature from the second image is exactly where and how it is drawn in "
    "the first image, same size, same pose; where the first image shows only its dark shadow, the "
    "creature is hidden behind that surface and only its dark shadow shows through. "
    f"{t['accion']} The creature: {t['personaje']} {SOLA} {FOTO}"
)


async def main(ronda: str) -> None:
    C = OUT.parent / "juez" / ronda
    C.mkdir(parents=True, exist_ok=True)
    c2_capas_klein.C = C
    b = PROD / "bocetos"
    fig_b, esc_b = Image.open(b / "personaje.png"), Image.open(b / "escenario.png")
    sb_entero, _ = storyboard(fig_b, esc_b)
    sb_entero_p = C / "storyboard_entero.png"
    sb_entero.save(sb_entero_p)
    sil = silueta(fig_b, TAM)
    llm = LLMFactory.get_provider()
    zonas_de, lugar_de = os.environ.get("ZONAS_DE"), os.environ.get("LUGAR_DE")
    if zonas_de:  # §9: lo que ya pasó queda fijo (las zonas de una ronda anterior)
        from que_tapa import _Zona
        from que_tapa import zonas as _zonas

        et, _ = _zonas(esc_b)
        zs = [
            _Zona(**z)
            for z in json.loads((OUT.parent / "juez" / zonas_de / "zonas.json").read_text())
        ]
        lugar = (
            (OUT.parent / "juez" / lugar_de / "lugar.txt").read_text().strip() if lugar_de else ""
        )
    else:
        et, zs, lugar = await que_tapa(
            llm,
            esc_b,
            sil,
            sb_entero_p,
            ENTRADA["place_description"],
            ENTRADA["figure_action"],
            C,
            rol=os.environ.get("ROL_ZONAS", "miniatura"),
        )
    (C / "lugar.txt").write_text(lugar)
    print({"lugar": lugar}, flush=True)
    for z in zs:
        print(z.model_dump(), flush=True)
    delante = mascara(et, [z.numero for z in zs if z.delante], TAM)
    lib = liberar_llm()
    if lib:
        await lib()
    sb, _, _ = storyboard_con(fig_b, esc_b, delante)
    sb_p = C / "storyboard_tapado.png"
    sb.save(sb_p)
    pedido = PEDIDO.replace("{lugar}", lugar).strip()
    (C / "pedido.txt").write_text(pedido)
    (C / "zonas.json").write_text(
        json.dumps([z.model_dump() for z in zs], indent=1, ensure_ascii=False)
    )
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
    (C / "medidas.json").write_text(json.dumps(filas, indent=1))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
