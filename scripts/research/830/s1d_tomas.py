"""S1d: la toma 2 (primer plano, semilla 11) sin luz en la boca, cambiando una cosa por vez.

- fuerza_05:  la primera pasada se aferra menos a la imagen (0,5 en vez de 0,7): más movimiento.
- sampler:    los samplers de la plantilla oficial (euler_ancestral_cfg_pp / euler_cfg_pp).
- sampler_res: el sampler oficial + la primera pasada a 544 × 288 (en vez de 416 × 224).
La base es la toma 2 de hoy. Se monta con la voz original 0,12 s antes (prueba A).
Uso: uv run python scripts/research/830/s1d_tomas.py
"""
import asyncio
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810"), str(AQUI)]
import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s0v_video import EXTRA, PROMPT  # noqa: E402
from s1b_guia import dura, montar  # noqa: E402

S = AQUI / "salidas/s0v"
OUT = AQUI / "salidas/s1d"
I, SEMILLA = 2, 11
VARIANTES = {
    "fuerza_05": {"fuerza_1": 0.5},
    "sampler": {"sampler_1": "euler_ancestral_cfg_pp", "sampler_2": "euler_cfg_pp"},
    # elegido el sampler (2026-12-05): encima, la primera pasada más grande (entra: 11,2 GB con la luz)
    "sampler_res": {"sampler_1": "euler_ancestral_cfg_pp", "sampler_2": "euler_cfg_pp", "ancho_1": 544, "alto_1": 288},
}


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    s = dura(S / f"voz_{I}.wav")
    c = A.ClienteVideo()
    await c.liberar()
    for nombre, extra in VARIANTES.items():
        toma = OUT / f"toma{I}_{nombre}_crudo.mp4"
        if toma.exists():
            continue
        r = await c.clip("ltx", {"prompt": PROMPT + EXTRA["cerca"], "segundos": round(s, 3), "ancho_1": 416,
                                 "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": SEMILLA,
                                 "prefijo": f"spec830/s1d_{nombre}", **extra},
                         {"imagen": S / "plano_cerca.png", "audio": S / f"guia_{I}.wav"}, toma)
        print(nombre, r, flush=True)
    await c.liberar()
    for nombre in VARIANTES:
        montar(OUT / f"toma{I}_{nombre}_crudo.mp4", OUT / f"toma{I}_{nombre}.mp4")
        print("montada", nombre, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
