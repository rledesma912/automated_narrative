"""Spec-910 P1: de la hojita de una toma al storyboard animado con la voz.

uv run python scripts/research/910/storyboard.py <toma> [--cuadros 1,30,60]
"""
import argparse
import json
import subprocess
import time
from pathlib import Path

import yaml
from PIL import Image, ImageFilter

AQUI = Path(__file__).parent
RAIZ = AQUI.parents[2]
INTRO = next((RAIZ / "data/dev/calabaza").glob("*/intro"))


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)


ap = argparse.ArgumentParser()
ap.add_argument("toma")
ap.add_argument("--cuadros", default="")
ap.add_argument("--tramo", type=int, default=5)
ap.add_argument("--palabra", type=float, default=1.88, help="el segundo de la palabra fuerte")
a = ap.parse_args()
if a.toma.startswith("mov_"):  # un movimiento del banco, acomodado a una frase
    from banco import hojita

    toma = hojita(a.toma[4:], a.tramo, a.palabra)
else:
    toma = yaml.safe_load((AQUI / "tomas" / f"{a.toma}.yaml").read_text())
sal = RAIZ / "tmp/910" / a.toma
sal.mkdir(parents=True, exist_ok=True)
for viejo in sal.glob("c_*.png"):
    viejo.unlink()
v = toma.get("voz")
estado = json.loads((INTRO / "estado.json").read_text())
if "tramo" in toma:  # el tramo del plan del sitio
    tr = estado["tramos"][toma["tramo"] - 1]
    v = {"oracion": tr["oracion"], "desde": tr["desde_o"], "hasta": tr["hasta_o"], "dura": tr["dura"]}
orac = estado["oraciones"][v["oracion"]]
ff("-ss", v["desde"], "-t", v["hasta"] - v["desde"], "-i", INTRO / orac["archivo"],
   "-af", "apad", "-t", v["dura"], "-ac", 1, sal / "voz.wav")  # fmt: skip
Image.open(RAIZ / "data/banco/calabaza/cripta.png").convert("RGB").resize((1664, 896)).filter(
    ImageFilter.GaussianBlur(14)
).save(sal / "fondo.png")
datos = {**toma, "dura": v["dura"], "voz": str(sal / "voz.wav"), "fondo": str(sal / "fondo.png"),
         "salida": str(sal),
         "cuadros": [int(c) for c in a.cuadros.split(",") if c]}  # fmt: skip
(sal / "toma.json").write_text(json.dumps(datos))
t0 = time.time()
p = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                    AQUI / "calabaza3d.py", "--", sal / "toma.json"], capture_output=True, text=True)  # fmt: skip
if p.returncode:
    raise SystemExit((p.stdout + p.stderr)[-3000:])
print(f"Blender: {time.time() - t0:.0f} s")
if not datos["cuadros"]:
    ff("-framerate", 24, "-i", sal / "c_%04d.png", "-i", sal / "voz.wav", "-c:v", "libx264", "-crf", 16,
       "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", sal / "storyboard.mp4")  # fmt: skip
    print(sal / "storyboard.mp4")
