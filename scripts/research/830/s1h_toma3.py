"""S1h: la toma 3 (de costado) del intro calmo terminó de espaldas. Dos intentos, una cosa por vez:
- semilla7:  mismo prompt calmo, otra semilla (lo que haría «Otra toma»).
- mira:      semilla 11, el de costado dice que mira hacia la cámara (sin decir lo que no hace).
Uso: uv run python scripts/research/830/s1h_toma3.py
"""
import asyncio
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810"), str(AQUI)]
import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s1b_guia import dura  # noqa: E402
from s1f_calma import EXTRA, PROMPT, montar  # noqa: E402

S = AQUI / "salidas/s0v"
OUT = AQUI / "salidas/s1h"
I = 3
VARIANTES = {
    "semilla7": (7, EXTRA["lado"]),
    "mira": (11, " Seen from the side, he turns his face toward the camera as he talks."),
}


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    s = dura(S / f"voz_{I}.wav")
    c = A.ClienteVideo()
    await c.liberar()
    for nombre, (semilla, extra) in VARIANTES.items():
        toma = OUT / f"toma3_{nombre}_crudo.mp4"
        if not toma.exists():
            r = await c.clip("ltx", {"prompt": PROMPT + extra, "segundos": round(s, 3), "ancho_1": 416,
                                     "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": semilla,
                                     "prefijo": f"spec830/s1h_{nombre}"},
                             {"imagen": S / "plano_lado.png", "audio": S / f"guia_{I}.wav"}, toma)
            print(nombre, r, flush=True)
        montar(toma, I, OUT / f"toma3_{nombre}.mp4")
    await c.liberar()
    montar(AQUI / "salidas/s1g/toma_3.mp4", I, OUT / "toma3_espalda.mp4")
    print("FIN", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
