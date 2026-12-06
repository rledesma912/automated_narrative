"""S1i: el nivel intermedio. Lo calmo dejó la boca quieta en el plano medio (tomas 1 y 3) (2026-12-05).

Igual que lo calmo (cuerpo quieto, euler, semilla 11), pero la boca se mueve **en cada palabra**, a medio abrir.
La toma 3 con «gira hacia la cámara» (s1h, la que tuvo sentido).
Uso: uv run python scripts/research/830/s1i_boca_media.py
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
from s1f_calma import EXTRA, montar  # noqa: E402

S = AQUI / "salidas/s0v"
OUT = AQUI / "salidas/s1i"
PROMPT = (
    "A live-action horror host with a carved orange pumpkin head, glowing violet eyes and black "
    "headphones talks to the camera into his handheld microphone inside a candle-lit crypt. "
    "He is clearly speaking: his carved mouth opens halfway and closes on every word, in rhythm with his voice. "
    "His head and body stay steady and calm. Candles flicker in the background. "
    "Static camera, cinematic, sharp focus on the moving mouth."
)
TOMAS = {
    1: ("medio", EXTRA["medio"]),
    3: ("lado", " Seen from the side, he turns his face toward the camera as he talks."),
}


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    c = A.ClienteVideo()
    await c.liberar()
    for i, (plano, extra) in TOMAS.items():
        toma = OUT / f"toma{i}_media_crudo.mp4"
        if not toma.exists():
            s = dura(S / f"voz_{i}.wav")
            r = await c.clip("ltx", {"prompt": PROMPT + extra, "segundos": round(s, 3), "ancho_1": 416,
                                     "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": 11,
                                     "prefijo": f"spec830/s1i_{i}"},
                             {"imagen": S / f"plano_{plano}.png", "audio": S / f"guia_{i}.wav"}, toma)
            print(i, r, flush=True)
        montar(toma, i, OUT / f"toma{i}_media.mp4")
    await c.liberar()
    print("FIN", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
