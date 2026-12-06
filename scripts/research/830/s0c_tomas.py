"""Spike de climas: la Calabaza en la puerta de la cripta (dos tomas: voz 1 y voz 4+5)."""
import asyncio
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps

RAIZ = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810")]
import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402

S = Path(__file__).parent / "salidas/s0v"
C = Path(__file__).parent / "salidas/s0c"
W, H = 1664, 896
PROMPT = (
    "A live-action horror host with a carved orange pumpkin head, glowing violet eyes and black "
    "headphones talks straight to the camera into his handheld microphone outside a stone mausoleum at "
    "night. He is speaking every word out loud: his jagged carved mouth opens wide and closes again on each "
    "syllable, jaw dropping and snapping shut, lips of pumpkin skin stretching into a wicked grin. His "
    "carved brows move, his head nods slightly with the rhythm of his speech. A steady wind moves the edges "
    "of his black cape. Static camera, cinematic, sharp focus on the moving mouth."
)
PLANOS = {"medio": (0.92, (0.42, 0.34), 1.35, 2, 0.40), "cerca": (1.5, (0.56, 0.46), 1.9, 7, 0.40)}


def planos():
    fig = Image.open(S / "figura.png").convert("RGB")
    m = Image.open(S / "figura_m.png").convert("L").resize(fig.size).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    fig = ImageChops.multiply(ImageEnhance.Brightness(fig).enhance(0.88), Image.new("RGB", fig.size, (228, 236, 255)))
    borde = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(5)))
    fig = Image.composite(ImageChops.screen(fig, Image.new("RGB", fig.size, (150, 90, 40))), fig, borde.point(lambda v: v // 2))
    puerta = Image.open(C / "puerta_33.png").convert("RGB")
    for n, (e, (fx, fy), z, b, py) in PLANOS.items():
        fondo = ImageOps.fit(puerta, (round(W * z), round(H * z)), Image.Resampling.LANCZOS)
        x0, y0 = (fondo.width - W) // 2, round((fondo.height - H) * py)
        fondo = fondo.crop((x0, y0, x0 + W, y0 + H)).filter(ImageFilter.GaussianBlur(b))
        f = fig.resize((round(fig.width * e), round(fig.height * e)), Image.Resampling.LANCZOS)
        fondo.paste(f, (round(W * fx - 655 * e), round(H * fy - 270 * e)), m.resize(f.size, Image.Resampling.LANCZOS))
        fondo.resize((832, 448), Image.Resampling.LANCZOS).save(C / f"plano_{n}.png")


async def main():
    planos()
    if "planos" in sys.argv:
        return
    import subprocess
    c = A.ClienteVideo()
    await c.liberar()
    for i, plano in ((1, "medio"), (2, "cerca")):
        s = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(S / f"voz_{i}.wav")], capture_output=True, text=True).stdout)
        r = await c.clip("ltx", {"prompt": PROMPT, "segundos": round(s, 3), "ancho_1": 416, "alto_1": 224,
                                 "cuadros": V2.cuadros_ltx(s), "semilla": 11, "prefijo": f"spec830/s0c_{i}"},
                         {"imagen": C / f"plano_{plano}.png", "audio": S / f"guia_{i}.wav"}, C / f"toma_{i}.mp4")
        print(i, r, flush=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(C / f"toma_{i}.mp4"), "-i", str(S / f"voz_{i}.wav"), "-map", "0:v", "-map", "1:a", "-t", str(s),
                        "-vf", "scale=1280:-2:flags=lanczos,fps=24", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(C / f"puerta_{i}.mp4")], check=True)
    await c.liberar()


asyncio.run(main())
