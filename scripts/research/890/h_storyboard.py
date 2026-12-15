"""Spec-890 §7.5, H1–H4: el storyboard (sus dos bocetos juntos) → una foto que conserva la composición.

H1 Qwen-Edit 2511 · H2 + Anything2Real · H4 FLUX.2 Klein 4B (sin y con su Anything2Real)
H3 = cada una de esas → Z-Image con ControlNet sobre las líneas de Yael (poco cambio), para la textura.
Todas con el color del canal (Python). Salidas en tmp/890/h/.

Uso (host): COMFY_URL=http://localhost:8188 PYTHONPATH=. uv run python scripts/research/890/h_storyboard.py
"""

import asyncio
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

sys.path.insert(0, str(Path(__file__).parent))
from storyboard import storyboard  # noqa: E402

from src.application.services.miniatura import imagen as im_  # noqa: E402
from src.application.services.miniatura.arte import arte  # noqa: E402
from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402

A = arte()
AQUI = Path(__file__).parent
WF = AQUI / "workflows"
WF_APP = Path("config/miniatura/workflows")
PROD = Path("data/prod/miniaturas/c28b2c74-27d9-4e94-8544-a98e764fb50d")
OUT = Path("tmp/890/h")
SEMILLAS = [11, 23]

t = json.loads(Path("tmp/890/prod_thumbnail.json").read_text())["texts"]
PDV = (
    "Seen from inside a dark camping tent at night, looking out through its open entrance: the "
    "inner tent walls frame the view on both sides, and the dark forest is outside."
)
FOTO = "Real photograph at night, very low light, sharp focus, crisp real detail, cold blue-grey tones, deep blacks."
QWEN = (
    f"Change picture 1 to a realistic photograph. {PDV} The creature from picture 2 is exactly where "
    f"and how it is drawn in picture 1, same size, same pose. {t['accion']} Keep the creature exactly "
    f"as in picture 2: {t['personaje']} Keep the framing and the camera position of picture 1. {FOTO}"
)
KLEIN = (
    f"A realistic photograph of the scene drawn in the first image, with the same composition, framing "
    f"and camera position. {PDV} The creature from the second image is exactly where and how it is "
    f"drawn in the first image, same size, same pose. {t['accion']} The creature: {t['personaje']} {FOTO}"
)
ZFOTO = f"A real photograph. {PDV} {t['accion']} The creature: {t['personaje']} {FOTO}"


def nitidez(p: Path) -> float:
    g = ImageOps.grayscale(Image.open(p)).resize((1280, 720))
    lap = g.filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], 1, 128))
    return ImageStat.Stat(lap).var[0]


def composicion(p: Path, guia: Image.Image) -> float:
    """Cuánto de las líneas de su storyboard aparecen como bordes en el resultado (0–1)."""
    lineas = guia.convert("L").resize((320, 180)).point(lambda v: 255 if v > 128 else 0)
    r = ImageOps.grayscale(Image.open(p)).resize((320, 180)).filter(ImageFilter.FIND_EDGES)
    r = (
        ImageOps.autocontrast(r, cutoff=2)
        .point(lambda v: 255 if v > 60 else 0)
        .filter(ImageFilter.MaxFilter(5))
    )
    tot = sum(1 for v in lineas.getdata() if v)
    hit = sum(1 for a, b in zip(lineas.getdata(), r.getdata(), strict=True) if a and b)
    return round(hit / max(1, tot), 3)


def color(p: Path, destino: Path) -> Path:
    im = Image.open(p).convert("RGB").resize((1280, 720))
    alfa = Image.new("L", im.size, 0)
    im_.colorear(im, alfa, "desaturado", "gris_azul", A).save(destino, quality=92)
    return destino


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    b = PROD / "bocetos"
    sb, _ = storyboard(Image.open(b / "personaje.png"), Image.open(b / "escenario.png"))
    sb_png = OUT / "storyboard.png"
    sb.save(sb_png)
    guia = im_.guia_bocetos(Image.open(b / "personaje.png"), Image.open(b / "escenario.png"), A)
    guia_png = OUT / "guia_bocetos.png"
    guia.save(guia_png)
    criatura = OUT / "criatura.png"
    im_.sobre_gris(Image.open(PROD / "piezas" / "personaje.png").convert("RGBA")).save(criatura)
    c = ComfyClient(timeout=3600)
    filas = []
    variantes = [
        ("h1_qwen", "qwen_storyboard", QWEN, 0.0),
        ("h2_qwen_a2r", "qwen_storyboard", QWEN, 0.8),
        ("h4_klein", "klein_ref", KLEIN, 0.0),
        ("h4_klein_a2r", "klein_ref", KLEIN, 0.8),
    ]
    solo = sys.argv[1:]  # opcional: nombres a correr
    for nombre, receta, prompt, lora in variantes:
        if solo and nombre not in solo:
            continue
        for s in SEMILLAS:
            t0 = time.monotonic()
            crudo = await c.correr_video(
                receta,
                {"prompt": prompt, "semilla": s, "lora": lora},
                {"storyboard": sb_png, "criatura": criatura},
                OUT / f"{nombre}_s{s}.png",
                WF,
            )
            seg = round(time.monotonic() - t0)
            # H3: la textura de foto con Z-Image y sus líneas de guía
            entrada = OUT / f"{nombre}_s{s}_1280.png"
            Image.open(crudo).convert("RGB").resize((1280, 720)).save(entrada)
            h3 = await c.correr_video(
                "foto_controlnet",
                {"prompt": ZFOTO, "semilla": s, "cambio": 0.4, "fuerza": 0.45},
                {"imagen": entrada, "guia": guia_png},
                OUT / f"{nombre}_s{s}_h3.png",
                WF_APP,
            )
            for etiqueta, p in ((nombre, crudo), (nombre + "+h3", h3)):
                jpg = color(p, OUT / f"{etiqueta.replace('+', '_')}_s{s}.jpg")
                fila = {
                    "variante": etiqueta,
                    "semilla": s,
                    "seg": seg,
                    "nitidez": round(nitidez(jpg)),
                    "composicion": composicion(jpg, guia),
                    "brillo": round(ImageStat.Stat(ImageOps.grayscale(Image.open(jpg))).mean[0]),
                }
                print(fila, flush=True)
                filas.append(fila)
    for p in sorted(PROD.glob("tanda_2/*.jpg")):
        fila = {
            "variante": f"prod_{p.stem}",
            "nitidez": round(nitidez(p)),
            "composicion": composicion(p, guia),
            "brillo": round(ImageStat.Stat(ImageOps.grayscale(Image.open(p))).mean[0]),
        }
        print(fila, flush=True)
        filas.append(fila)
    await c.liberar()
    (OUT / f"medidas{'_' + '_'.join(solo) if solo else ''}.json").write_text(
        json.dumps(filas, indent=1)
    )


if __name__ == "__main__":
    asyncio.run(main())
