"""S1g: el intro completo con el prompt calmo y el sampler de antes (elegido por la familia el 2026-12-05) y la voz 0,12 s antes (prueba A).

Mismos planos, guías y semilla 11; el prompt calmo de s1f y euler. Las tomas 1 y 2 se reusan de s1f.
La voz se corre en el intro entero (como en A), no toma por toma.
Uso: uv run python scripts/research/830/s1g_intro_calma.py
"""
import asyncio
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810"), str(AQUI)]
import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s0v_video import PLANOS  # noqa: E402
from s1f_calma import EXTRA, PROMPT  # noqa: E402
from s1b_guia import dura, ff  # noqa: E402

S = AQUI / "salidas/s0v"
OUT = AQUI / "salidas/s1g"
SEMILLA, ANTES = 11, 0.12
SAMPLER = {}  # euler, el de antes


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for i in (1, 2):
        reusada = AQUI / f"salidas/s1f/toma{i}_calma_euler_crudo.mp4"
        if reusada.exists() and not (OUT / f"toma_{i}.mp4").exists():
            shutil.copy(reusada, OUT / f"toma_{i}.mp4")
    c = A.ClienteVideo()
    await c.liberar()
    for i, plano in enumerate(PLANOS, start=1):
        toma = OUT / f"toma_{i}.mp4"
        if toma.exists():
            continue
        s = dura(S / f"voz_{i}.wav")
        r = await c.clip("ltx", {"prompt": PROMPT + EXTRA[plano], "segundos": round(s, 3), "ancho_1": 416,
                                 "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": SEMILLA,
                                 "prefijo": f"spec830/s1g_{i}", **SAMPLER},
                         {"imagen": S / f"plano_{plano}.png", "audio": S / f"guia_{i}.wav"}, toma)
        print(i, plano, r, flush=True)
    await c.liberar()
    partes = []
    for i in range(1, len(PLANOS) + 1):
        voz = S / f"voz_{i}.wav"
        p = OUT / f"parte_{i}.mp4"
        ff("-i", OUT / f"toma_{i}.mp4", "-i", voz, "-map", "0:v", "-map", "1:a", "-t", dura(voz),
           "-vf", "scale=1280:-2:flags=lanczos,fps=24", "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", p)
        partes.append(p)
    lista = OUT / "lista.txt"
    lista.write_text("".join(f"file '{p.resolve()}'\n" for p in partes))
    junto = OUT / "intro_junto.mp4"
    ff("-f", "concat", "-safe", 0, "-i", lista, "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", junto)
    ff("-i", junto, "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-af",
       f"atrim=start={ANTES},asetpts=PTS-STARTPTS,apad", "-shortest", "-c:a", "aac", "-b:a", "192k",
       "-movflags", "+faststart", OUT / "intro_calma.mp4")
    print("INTRO", dura(OUT / "intro_calma.mp4"), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
