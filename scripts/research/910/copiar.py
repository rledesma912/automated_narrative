"""Spec-910 P2: LTX genera la toma copiando el storyboard (Union Control).

uv run --with opencv-python-headless,numpy python scripts/research/910/copiar.py <toma> --guia prof|bordes [--fuerza 1] [--semilla 11]

La misma imagen de arranque, voz, prompt y compuerta de audio que hoy (`ltx_boca`). Cambia: el
complemento Union Control con la guía, y una sola pasada a 832 x 448 (la guía entra a la mitad: en
la pasada chica, 416 x 224, los dientes se pierden y la medida no divide justo).
"""
import argparse
import asyncio
import json
import math
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ))
from src.application.services.calabaza.config import WORKFLOWS, prompt  # noqa: E402
from src.infrastructure.adapters.comfy.client import ComfyClient, llenar  # noqa: E402

LORA = "ltx-2.3-22b-ic-lora-union-control-ref0.5.safetensors"
FILTRO = "highpass=f=80,acompressor=threshold=-30dB:ratio=8:attack=5:release=80:makeup=8,loudnorm=I=-12:TP=-1"

QUIETO = "His head and body stay steady and calm."
# Sin esto, a veces la boca se ilumina de violeta por dentro, como los ojos.
BOCA = "Only his eyes glow: the inside of his carved mouth is hollow, black and unlit."
MANOS = "His hands stay still, holding the microphone. "
assert QUIETO in prompt("cerca")


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)


def cripta():
    """La profundidad de la cripta en plano medio, a mano: el pasillo, las columnas y las repisas.

    Con el fondo liso, LTX toma el giro de la cabeza por un giro de cámara e inventa más pasillo.
    """
    import numpy as np

    y, x = np.mgrid[0:448, 0:832].astype(float)
    dx, dy = np.abs(x - 416) / 416, np.where(y < 190, (190 - y) / 190, (y - 190) / 258)
    m = 0.02 + 0.3 * np.maximum(dx, np.hypot(dx * 0.8, dy * 0.9)).clip(0, 1) ** 1.4  # la bóveda
    for x0, x1, y0, suma in (
        (0, 48, 195, 0.12), (790, 832, 195, 0.12),   # las columnas de adelante
        (28, 178, 297, 0.08), (655, 805, 292, 0.08),  # las repisas de las velas
        (178, 236, 205, 0.05), (205, 285, 268, 0.04),  # la columna y la repisa del fondo
        (0, 240, 20, 0.02), (640, 832, 20, 0.02),
    ):  # fmt: skip
        m[(x >= x0) & (x < x1) & (y >= y0)] += suma
    return (m.clip(0, 0.45) * 255).astype(np.uint8)


def armar_guia(toma: Path, tipo: str, sal: Path, cuadros: int) -> Path:
    destino = sal / f"guia_{toma.name}_{tipo}.mp4"
    carpeta = sal / f"{toma.name}_{tipo}"
    carpeta.mkdir(parents=True, exist_ok=True)
    if tipo == "prof":
        subprocess.run(["blender", "-b", toma / "calabaza.blend", "--python-exit-code", "1", "--python",
                        Path(__file__).parent / "profundidad.py", "--", carpeta], check=True, capture_output=True)  # fmt: skip
        patron = carpeta / "d_%04d.png"
        if json.loads((toma / "toma.json").read_text())["pose"].endswith("_medio"):
            import cv2
            import numpy as np

            fondo = cv2.GaussianBlur(cripta(), (3, 3), 0)
            for p in sorted(carpeta.glob("d_*.png")):
                g = cv2.imread(str(p), 0)
                liso = np.abs(g.astype(int) - int(g[5, 5])) <= 1
                cv2.imwrite(str(p), np.where(liso, fondo, g))
    else:
        import cv2

        for p in sorted(toma.glob("c_*.png")):
            g = cv2.GaussianBlur(cv2.imread(str(p), 0), (3, 3), 0)
            cv2.imwrite(str(carpeta / p.name), cv2.Canny(g, 40, 110))
        patron = carpeta / "c_%04d.png"
    # LTX pide 8k + 1 cuadros: el último se repite.
    ff("-framerate", 24, "-i", patron, "-vf", "tpad=stop=16:stop_mode=clone", "-frames:v", cuadros,
       "-c:v", "libx264", "-crf", 8, "-pix_fmt", "yuv420p", destino)  # fmt: skip
    return destino


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("toma")
    ap.add_argument("--guia", default="prof", choices=["prof", "bordes"])
    ap.add_argument("--fuerza", type=float, default=1.0)
    ap.add_argument("--semilla", type=int, default=11)
    ap.add_argument("--marca", default="", help="se suma al nombre")
    a = ap.parse_args()
    toma = RAIZ / "tmp/910" / a.toma
    sal = RAIZ / "tmp/910/p2"
    sal.mkdir(parents=True, exist_ok=True)
    hoja = json.loads((toma / "toma.json").read_text())
    dura, pose = hoja["dura"], hoja["pose"]
    cuadros = 8 * math.ceil(dura * 24 / 8) + 1
    guia = armar_guia(toma, a.guia, sal, cuadros)
    voz = sal / f"voz_{a.toma}.wav"
    ff("-i", toma / "voz.wav", "-af", FILTRO, "-t", dura, "-ac", 1, "-ar", 16000, voz)

    c = ComfyClient(timeout=1800)
    sube = {k: await c.subir(p, "spec910", "application/octet-stream") for k, p in
            {"imagen": RAIZ / "data/banco/calabaza/poses" / f"{pose}.png", "audio": voz, "guia": guia}.items()}  # fmt: skip
    import yaml

    base = WORKFLOWS / "ltx_boca"
    g = json.loads((base / "workflow.api.json").read_text())
    params = yaml.safe_load((base / "params.yaml").read_text())["params"]
    g = llenar(g, params, {"imagen": sube["imagen"], "audio": sube["audio"], "prompt": prompt(pose.rsplit("_", 1)[1]).replace(QUIETO, f"He is an expressive storyteller: {hoja['gesto']}").replace(MANOS, "") + " " + BOCA,
                           "segundos": round(dura, 3), "ancho_1": 832, "alto_1": 448, "cuadros": cuadros,
                           "semilla": a.semilla, "escala_audio": 0.93, "fuerza_1": 1.0, "prefijo": "spec910/copia"})  # fmt: skip
    for n in range(24, 35):
        if n != 28:
            g.pop(str(n))
    g["40"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["2", 0], "lora_name": LORA, "strength_model": 1.0}}
    g["41"] = {"class_type": "GetICLoRAParameters", "inputs": {"iclora_model": ["40", 0]}}
    g["42"] = {"class_type": "LoadVideo", "inputs": {"file": sube["guia"]}}
    g["43"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["42", 0]}}
    g["44"] = {"class_type": "LTXVAddGuide", "inputs": {
        "positive": ["6", 0], "negative": ["6", 1], "vae": ["1", 2], "latent": ["16", 0],
        "image": ["43", 0], "frame_idx": 0, "strength": a.fuerza, "iclora_parameters": ["41", 0]}}  # fmt: skip
    g["39"]["inputs"]["model"] = ["40", 0]
    g["17"]["inputs"]["video_latent"] = ["44", 0 + 2]
    g["18"]["inputs"].update(positive=["44", 0], negative=["44", 1])
    g["28"]["inputs"].update(positive=["44", 0], negative=["44", 1], latent=["23", 0])
    g["35"]["inputs"]["samples"] = ["28", 2]
    g["36"]["inputs"]["samples"] = ["23", 1]

    t0 = time.time()
    async with c._http() as h:
        r = await h.post("/prompt", json={"prompt": g, "client_id": c.client_id})
    if r.status_code != 200:
        raise SystemExit(r.text[:3000])
    hist = await c._esperar("copiar", r.json()["prompt_id"])
    v = [x for o in hist["outputs"].values() for k in ("images", "video", "gifs") for x in o.get(k, [])][0]
    r = await c._get("/view", params={"filename": v["filename"], "subfolder": v["subfolder"], "type": v["type"]})
    nombre = f"{a.toma}_{a.guia}_f{a.fuerza:g}_s{a.semilla}{a.marca}"
    cruda = sal / f"{nombre}_cruda.mp4"
    cruda.write_bytes(r.content)
    ff("-i", cruda, "-i", toma / "voz.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
       "-b:a", "160k", "-t", dura, sal / f"{nombre}.mp4")  # fmt: skip
    print(f"{nombre}: {time.time() - t0:.0f} s")


asyncio.run(main())
