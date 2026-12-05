"""Spike del intro: cada oración con su plano (LTX-2.3), dos semillas, y el intro armado con la voz
original. Para LTX va una copia de la voz comprimida y más fuerte (S1)."""
import asyncio
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810")]
import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402

S = Path(__file__).parent / "salidas/s0v"
SEG = Path(__file__).parent / "salidas/s1/intro/oraciones_1/segments"
FUERTE = "highpass=f=80,acompressor=threshold=-30dB:ratio=8:attack=5:release=80:makeup=8,loudnorm=I=-12:TP=-1"
PLANOS = ["medio", "cerca", "lado", "cerca", "medio"]
PROMPT = (
    "A live-action horror host with a carved orange pumpkin head, glowing violet eyes and black "
    "headphones talks straight to the camera into his handheld microphone inside a candle-lit crypt. "
    "He is speaking every word out loud: his jagged carved mouth opens wide and closes again on each "
    "syllable, jaw dropping and snapping shut, lips of pumpkin skin stretching into a wicked grin. His "
    "carved brows move, his head nods slightly with the rhythm of his speech. Candles flicker in the "
    "background. Static camera, cinematic, sharp focus on the moving mouth."
)
EXTRA = {
    "medio": " His free gloved hand gestures as he talks.",
    "cerca": " Close-up of his face.",
    "lado": " He leans a little toward the camera as if sharing a secret.",
}


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)


def dura(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True, check=True).stdout)


async def main():
    c = A.ClienteVideo()
    await c.liberar()
    reg = {}
    for sem in (11, 7):
        for i, plano in enumerate(PLANOS, start=1):
            orig = SEG / f"{i:03d}_seg.wav"
            cola = 0.3 if i < 5 else 0.9
            voz = S / f"voz_{i}.wav"
            ff("-i", orig, "-af", f"apad=pad_dur={cola}", "-ar", 44100, "-ac", 1, voz)
            guia = S / f"guia_{i}.wav"
            ff("-i", voz, "-ac", 1, "-ar", A.SR, "-af", FUERTE, "-ar", A.SR, "-sample_fmt", "s16", guia)
            s = dura(voz)
            mp4 = S / f"toma_{i}_s{sem}.mp4"
            if not mp4.exists():
                try:
                    reg[mp4.stem] = await c.clip(
                        "ltx",
                        {"prompt": PROMPT + EXTRA[plano], "segundos": round(s, 3), "ancho_1": 416,
                         "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": sem,
                         "prefijo": f"spec830/s0v_{i}"},
                        {"imagen": S / f"plano_{plano}.png", "audio": guia}, mp4)
                    print(mp4.stem, reg[mp4.stem], flush=True)
                except Exception as e:  # noqa: BLE001
                    print("FALLO", mp4.stem, e, flush=True)
        partes = []
        for i in range(1, 6):
            t = S / f"toma_{i}_s{sem}.mp4"
            if not t.exists():
                break
            p = S / f"parte_{i}_s{sem}.mp4"
            ff("-i", t, "-i", S / f"voz_{i}.wav", "-map", "0:v", "-map", "1:a", "-t", dura(S / f"voz_{i}.wav"),
               "-vf", "scale=1280:-2:flags=lanczos,fps=24", "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", p)
            partes.append(p)
        if len(partes) == 5:
            lista = S / f"lista_{sem}.txt"
            lista.write_text("".join(f"file '{p.resolve()}'\n" for p in partes))
            ff("-f", "concat", "-safe", 0, "-i", lista, "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", S / f"intro_s{sem}.mp4")
            print("INTRO", sem, dura(S / f"intro_s{sem}.mp4"), flush=True)
    await c.liberar()
    (S / "registro.json").write_text(json.dumps(reg, indent=1))
    print("FIN", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
