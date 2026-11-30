"""H1a, cuarta vuelta (Spec-800): la ropa que definieron el usuario y Yael (2026-11-30).

Remera violeta con dibujos de ramas, chaleco negro, capa negra con vivos violetas, pantalón
negro, botas y guantes negros (las manos de rama quedan escondidas). Qwen-Edit cambia solo la
ropa sobre la cabeza que eligió Yael; después Python vuelve a pegar la cabeza aprobada
(`h1a3_cabeza.proteger`) en dos versiones de los ojos: brillantes (la original) y tenues
(la de la Spec-810, la del video de LTX).

    set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 \\
    uv run python scripts/research/800/h1a4_ropa_final.py
"""

import asyncio
import sys
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from h1a3_cabeza import proteger  # noqa: E402

from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402

AQUI = Path(__file__).resolve().parent
SAL = AQUI / "h1a4/salidas"
BASE = AQUI / "h1a/salidas/avatar_sola_s11.png"  # ojos brillantes
CABEZAS = {"brillantes": BASE, "tenues": AQUI / "h1a3/salidas/ojos_py_70_200.png"}
PROMPTS = RAIZ / "config/personajes/prompts"

ROPA = (
    "He is tall and slender. He wears a fitted deep violet t-shirt printed with thin black "
    "drawings of twisted branches and roots across the chest, a fitted black waistcoat "
    "buttoned over the t-shirt, a long black cape hanging from his shoulders down to his calves "
    "with thin violet piping along all its edges, slim black trousers, black leather boots, and "
    "black leather gloves on both hands."
)
SEMILLAS = (7, 77, 777)


async def main():
    SAL.mkdir(parents=True, exist_ok=True)
    c = ComfyClient()
    prompt = (PROMPTS / "ropa.md").read_text().strip().format(ropa=ROPA)
    for s in SEMILLAS:
        d = SAL / f"ropa_s{s}.png"
        if not d.exists():
            await c.correr("boceto_a_imagen", {"prompt": prompt, "semilla": s}, {"boceto": BASE}, d)
            print(d.name, flush=True)
    await c.liberar()
    for s in SEMILLAS:
        nueva = Image.open(SAL / f"ropa_s{s}.png")
        for ojos, cab in CABEZAS.items():
            proteger(Image.open(cab).convert("RGB"), nueva).save(SAL / f"ropa_s{s}_{ojos}.png")


asyncio.run(main())
