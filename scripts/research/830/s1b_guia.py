"""S1b-B: la boca más dinámica cambiando solo la voz que guía a LTX (toma 2, primer plano, semilla 11).

- hoy:        la guía de s0v (FUERTE: compresión 8:1, empareja las sílabas). Ya generada.
- sin_comp:   la voz sin comprimir, solo subida de volumen hasta el pico.
- silabas:    expansión (los huecos entre sílabas bajan) + agudos (las consonantes golpean).
Todas se montan con la voz ORIGINAL 0,12 s antes (lo que eligió el usuario en A) y se mide cuánto se
mueve la boca. Uso: uv run python scripts/research/830/s1b_guia.py
"""
import asyncio
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810")]
import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402

AQUI = Path(__file__).parent
S = AQUI / "salidas/s0v"
OUT = AQUI / "salidas/s1b"
I, PLANO, SEMILLA, ANTES = 2, "cerca", 11, 0.12
sys.path.insert(0, str(AQUI))
from s0v_video import EXTRA, PROMPT  # noqa: E402  (mismo prompt)

GUIAS = {
    "sin_comp": "highpass=f=80",
    "silabas": "highpass=f=80,compand=attacks=0.002:decays=0.04:points=-80/-90|-40/-62|-28/-30|0/-1,treble=g=6:f=3000",
}


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)


def dura(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True, check=True).stdout)


def a_pico(origen: Path, filtro: str, destino: Path) -> None:
    """Aplica el filtro y sube el volumen hasta -1 dB de pico (sin comprimir)."""
    tmp = destino.with_suffix(".tmp.wav")
    ff("-i", origen, "-ac", 1, "-ar", A.SR, "-af", filtro, tmp)
    r = subprocess.run(["ffmpeg", "-i", str(tmp), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    pico = float(re.search(r"max_volume: (-?[\d.]+) dB", r).group(1))
    ff("-i", tmp, "-af", f"volume={-1 - pico}dB", "-ar", A.SR, "-sample_fmt", "s16", destino)
    tmp.unlink()


def montar(toma: Path, destino: Path) -> None:
    """La toma con la voz original 0,12 s antes, como el intro elegido en A."""
    voz = S / f"voz_{I}.wav"
    ff("-i", toma, "-i", voz, "-map", "0:v", "-map", "1:a", "-t", dura(voz),
       "-vf", "scale=1280:-2:flags=lanczos,fps=24", "-af", f"atrim=start={ANTES},asetpts=PTS-STARTPTS,apad",
       "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", destino)


def mueve(toma: Path) -> float:
    ini = Image.open(S / f"plano_{PLANO}.png").convert("RGB")
    with tempfile.TemporaryDirectory() as t:
        cs = [Image.open(c).convert("RGB").resize(ini.size) for c in A.cuadros_de(toma, Path(t))]
    z = A.zonas(ini)
    boca = [A._dif(cs[k - 1].crop(z.boca), cs[k].crop(z.boca)) for k in range(1, len(cs))]
    return round(sum(boca) / len(boca), 4)


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    voz = S / f"voz_{I}.wav"
    s = dura(voz)
    tomas = {"hoy": S / f"toma_{I}_s{SEMILLA}.mp4"}
    c = A.ClienteVideo()
    await c.liberar()
    for nombre, filtro in GUIAS.items():
        guia = OUT / f"guia_{nombre}.wav"
        a_pico(voz, filtro, guia)
        toma = OUT / f"toma{I}_{nombre}_crudo.mp4"
        if not toma.exists():
            r = await c.clip("ltx", {"prompt": PROMPT + EXTRA[PLANO], "segundos": round(s, 3), "ancho_1": 416,
                                     "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": SEMILLA,
                                     "prefijo": f"spec830/s1b_{nombre}"},
                             {"imagen": S / f"plano_{PLANO}.png", "audio": guia}, toma)
            print(nombre, r, flush=True)
        tomas[nombre] = toma
    await c.liberar()
    shutil.copy(S / f"guia_{I}.wav", OUT / "guia_hoy.wav")
    for nombre, toma in tomas.items():
        montar(toma, OUT / f"toma{I}_guia_{nombre}.mp4")
        print(f"{nombre}: la boca se mueve {mueve(toma)}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
