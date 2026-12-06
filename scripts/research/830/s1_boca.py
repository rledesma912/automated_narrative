"""S1 de la Spec-830, la boca: ¿LTX-2.3 mueve la boca con la voz susurrada de audiogen?

Dos tomas de primer plano (512², la receta `ltx` de la 810) con dos oraciones de S1: una larga
del intro y una corta del outro. La imagen de inicio es el primer plano de la 810
(`cara_inicio_0.png`). El MP4 lleva el audio original de audiogen.

    set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 \\
    uv run python scripts/research/830/s1_boca.py
"""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts/research/810"))

import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402

S1 = AQUI / "salidas/s1"
SAL = S1 / "boca"
INICIO = RAIZ / "scripts/research/810/v3/salidas/cara_inicio_0.png"
LADO = 512
TOMAS = {  # nombre → segmento de audiogen
    "intro_1": S1 / "intro/oraciones_1/segments/001_seg.wav",
    "outro_5": S1 / "outro/oraciones_1/segments/005_seg.wav",
}
SEMILLA = 11
# El de `810/v3_cara.py` (copiado: importar ese módulo corre su `main`).
PROMPT_CARA = (
    "Close-up of a character whose head is a carved orange pumpkin with black headphones, "
    "speaking into a black studio microphone. His carved mouth is very expressive: it opens wide, "
    "stretches into a wicked grin, tightens and snaps shut with the words, and his carved brows "
    "frown and lift. He tilts his head with dark humor, like a horror host telling a story. "
    "Candle light flickers on the pumpkin skin. Cinematic close-up."
)


def duracion(ruta: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(out.stdout)


def con_audio(video: Path, audio: Path, destino: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(audio), "-map", "0:v",
         "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", str(destino)],
        check=True,
    )  # fmt: skip


async def main():
    SAL.mkdir(parents=True, exist_ok=True)
    c = A.ClienteVideo()
    await c.liberar()
    registro = {}
    for nombre, seg in TOMAS.items():
        wav = A.a_wav16(seg, SAL / f"{nombre}.wav")
        s = duracion(wav)
        crudo = SAL / f"{nombre}_s{SEMILLA}_crudo.mp4"
        if not crudo.exists():
            med = await c.clip(
                "ltx",
                {
                    "prompt": PROMPT_CARA,
                    "segundos": round(s, 3),
                    "ancho_1": LADO // 2,
                    "alto_1": LADO // 2,
                    "cuadros": V2.cuadros_ltx(s),
                    "semilla": SEMILLA,
                    "prefijo": f"spec830/s1_{nombre}",
                },
                {"imagen": INICIO, "audio": wav},
                crudo,
            )
            registro[nombre] = {"segundos_audio": round(s, 2), **med}
            print(nombre, registro[nombre], flush=True)
        con_audio(crudo, seg, SAL / f"{nombre}.mp4")
    await c.liberar()
    if registro:
        (SAL / "registro.json").write_text(json.dumps(registro, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
