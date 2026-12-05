"""S1c: la toma 2 (primer plano, semilla 11) con la boca iluminada, cambiando una cosa por vez.

- luz:          la boca con luz violeta; LTX como hoy (primera pasada 416 × 224).
- luz_res:      además, la primera pasada más grande (544 × 288; si no entra en la placa, 480 × 256).
- luz_suave:    además, la segunda pasada vuelve a generar menos (sigmas desde 0,6 en vez de 0,85).
Se monta con la voz original 0,12 s antes (prueba A). Uso: uv run python scripts/research/830/s1c_tomas.py
"""
import asyncio
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810"), str(AQUI)]
import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s0v_video import EXTRA, PROMPT  # noqa: E402  (con guarda de __main__)
from s1b_guia import dura, montar  # noqa: E402

S = AQUI / "salidas/s0v"
OUT = AQUI / "salidas/s1c"
I, SEMILLA = 2, 11
LUZ = " A soft violet light glows from inside his carved mouth, so every opening of the mouth lights up as he talks."
VARIANTES = {
    "luz": {},
    "luz_res": {"ancho_1": 544, "alto_1": 288},
    "luz_suave": {"sigmas_2": "0.6, 0.4219, 0.0"},
}
RESPALDO_RES = {"ancho_1": 480, "alto_1": 256}


async def main():
    s = dura(S / f"voz_{I}.wav")
    c = A.ClienteVideo()
    await c.liberar()
    for nombre, extra in VARIANTES.items():
        toma = OUT / f"toma{I}_{nombre}_crudo.mp4"
        if toma.exists():
            continue
        base = {"prompt": PROMPT + EXTRA["cerca"] + LUZ, "segundos": round(s, 3), "ancho_1": 416, "alto_1": 224,
                "cuadros": V2.cuadros_ltx(s), "semilla": SEMILLA, "prefijo": f"spec830/s1c_{nombre}"}
        entradas = {"imagen": OUT / "plano_cerca_luz.png", "audio": S / f"guia_{I}.wav"}
        try:
            r = await c.clip("ltx", {**base, **extra}, entradas, toma)
        except Exception as e:  # noqa: BLE001
            if nombre != "luz_res":
                raise
            print("luz_res no entra:", str(e)[:300], "→ 480 × 256", flush=True)
            await c.liberar()
            r = await c.clip("ltx", {**base, **RESPALDO_RES}, entradas, toma)
            r["respaldo"] = "480x256"
        print(nombre, r, flush=True)
    await c.liberar()
    for nombre in VARIANTES:
        montar(OUT / f"toma{I}_{nombre}_crudo.mp4", OUT / f"toma{I}_{nombre}.mp4")
        print("montada", nombre, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
