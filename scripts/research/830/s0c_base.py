"""Spike de climas: la máscara de la Calabaza cuadro a cuadro (BiRefNet) y la puerta de la cripta (Z-Image)."""
import asyncio
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810")]
import arnes as A  # noqa: E402
import httpx  # noqa: E402

S = Path(__file__).parent / "salidas/s0v"
C = Path(__file__).parent / "salidas/s0c"
C.mkdir(parents=True, exist_ok=True)
PUERTA = (
    "A real cinematic wide photograph at night, outside an ancient stone mausoleum in an abandoned "
    "cemetery: a heavy arched stone doorway with rusted iron doors half open in the center, faint warm "
    "candle light glowing inside the doorway, two iron lanterns lit on both sides, wet black flagstones "
    "with puddles reflecting the lanterns, bare twisted trees and old tombstones on the sides, dark stormy "
    "blue sky, empty center. Very dark, high contrast, 35mm lens, film grain, real photograph."
)


async def mascara(c, mp4, destino):
    nombre = await c.subir_archivo(mp4)
    g = {
        "1": {"class_type": "LoadVideo", "inputs": {"file": nombre}},
        "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
        "3": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}},
        "4": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["3", 0], "image": ["2", 0]}},
        "5": {"class_type": "MaskToImage", "inputs": {"mask": ["4", 0]}},
        "6": {"class_type": "CreateVideo", "inputs": {"images": ["5", 0], "fps": 24}},
        "7": {"class_type": "SaveVideo", "inputs": {"video": ["6", 0], "filename_prefix": "spec830/mascara", "format": "mp4", "codec": "h264"}},
    }
    t = time.monotonic()
    async with httpx.AsyncClient(base_url=c.url, timeout=60) as h:
        r = await h.post("/prompt", json={"prompt": g, "client_id": c.client_id})
    if r.status_code != 200:
        raise RuntimeError(r.text[:1500])
    pid = r.json()["prompt_id"]
    while not (hist := (await c._get(f"/history/{pid}")).json().get(pid)):
        await asyncio.sleep(1)
    if hist["status"]["status_str"] == "error":
        raise RuntimeError(json.dumps(hist["status"])[:1500])
    a = hist["outputs"]["7"]["images"][0]
    r = await c._get("/view", params={"filename": a["filename"], "subfolder": a["subfolder"], "type": a["type"]})
    destino.write_bytes(r.content)
    print(destino.name, round(time.monotonic() - t, 1), "s", flush=True)


async def main():
    c = A.ClienteVideo()
    await c.liberar()
    if "puerta" in sys.argv:
        for s in (11, 22, 33):
            await c.correr("foto_img2img", {"prompt": PUERTA, "semilla": s, "cambio": 1.0}, {"imagen": S / "base.png"}, C / f"puerta_{s}.png")
            print("puerta", s, flush=True)
    for f in [a for a in sys.argv[1:] if a.endswith(".mp4")]:
        await mascara(c, Path(f), C / ("m_" + Path(f).name))
    await c.liberar()


asyncio.run(main())
