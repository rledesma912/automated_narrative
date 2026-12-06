"""S1 de la Spec-830, plan B de la boca: a LTX le llega una copia de la voz comprimida y más
fuerte (el MP4 conserva el audio original de audiogen). Solo la toma corta (`outro_5`), con dos
semillas, para comparar con la de `s1_boca.py`.

    set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 \\
    uv run python scripts/research/830/s1_boca_fuerte.py
"""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parents[2]))
sys.path.insert(0, str(AQUI.parent / "810"))

import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s1_boca import INICIO, LADO, PROMPT_CARA, SAL, TOMAS, con_audio, duracion  # noqa: E402

# Compresión fuerte (lo que susurra queda casi tan alto como lo que dice) y −12 LUFS.
FILTRO = "highpass=f=80,acompressor=threshold=-30dB:ratio=8:attack=5:release=80:makeup=8,loudnorm=I=-12:TP=-1"


def fuerte(origen: Path, destino: Path) -> Path:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(origen), "-ac", "1", "-ar", str(A.SR),
         "-af", FILTRO, "-sample_fmt", "s16", str(destino)],
        check=True,
    )  # fmt: skip
    return destino


async def main():
    c = A.ClienteVideo()
    await c.liberar()
    registro = {}
    seg = TOMAS["outro_5"]
    wav = fuerte(seg, SAL / "outro_5_fuerte.wav")
    s = duracion(wav)
    for semilla in (11, 7):
        crudo = SAL / f"outro_5_fuerte_s{semilla}_crudo.mp4"
        if not crudo.exists():
            med = await c.clip(
                "ltx",
                {"prompt": PROMPT_CARA, "segundos": round(s, 3), "ancho_1": LADO // 2,
                 "alto_1": LADO // 2, "cuadros": V2.cuadros_ltx(s), "semilla": semilla,
                 "prefijo": f"spec830/s1_fuerte_{semilla}"},
                {"imagen": INICIO, "audio": wav},
                crudo,
            )  # fmt: skip
            registro[f"s{semilla}"] = med
            print(semilla, med, flush=True)
        con_audio(crudo, seg, SAL / f"outro_5_fuerte_s{semilla}.mp4")
    await c.liberar()
    (SAL / "registro_fuerte.json").write_text(json.dumps(registro, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
