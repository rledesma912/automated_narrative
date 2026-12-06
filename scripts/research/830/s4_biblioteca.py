"""S4: la biblioteca de la Calabaza (Spec-830 §4.1), con el diseño definido (2026-12-05).

Lo de los chicos (el escenario, los FX, las fuentes) todavía no llegó: la cripta es la de prueba
(`s0v`, Z-Image) y se cambia por la de ellos cuando la compartan; todo se recompone sin GPU.

Etapas (cada una se saltea si ya está hecha):
- **poses:** 8 poses de inicio con Qwen-Edit desde la figura de la lámina (una por llamada, 2 semillas),
  recortadas (BiRefNet) y puestas en la cripta en su plano (medio, primer plano o de costado).
- **ojos:** los ojos que se encienden y se apagan, en Python sobre el primer plano (sin GPU).
- **escucha:** 2 planos de escucha de 4 s con LTX (con silencio de audio), en loop ida y vuelta.
- **detalles:** velas (Z-Image), y el micrófono con el guante y los auriculares (Qwen-Edit desde la figura).

    set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 \\
    uv run --with numpy python scripts/research/830/s4_biblioteca.py [etapa ...]
"""
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810"), str(AQUI)]
import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s1b_guia import ff  # noqa: E402

S0 = AQUI / "salidas/s0v"
OUT = AQUI / "salidas/s4"
FIGURA = S0 / "figura.png"  # la lámina del diseño definido, fondo gris
CRIPTA = S0 / "cripta_11.png"  # DE PRUEBA: manda el escenario de los chicos
W, H, FPS = 1664, 896, 24
SEMILLAS = (7, 77)
POSE = (RAIZ / "config/personajes/prompts/pose.md").read_text().strip()

# pose → (plano, qué hace). Tranquilas (los límites de la familia): el movimiento lo pone LTX.
POSES = {
    "bienvenida": ("medio", "he raises his free left hand in an open, calm welcoming gesture, palm up, like a host greeting his guests."),
    "secreto": ("cerca", "he leans his upper body slightly toward the camera, as if telling a secret, the microphone close to his carved mouth."),
    "senala": ("cerca", "he points the index finger of his free left hand at the viewer, calm and mischievous."),
    "capa": ("medio", "he holds the edge of his cape open with his free left hand, standing tall and theatrical."),
    "costado": ("lado", "his body is turned three quarters to the side and his face looks straight at the camera."),
    "pensativo": ("cerca", "he tilts his head slightly to one side and touches his headphone with his free left hand, thoughtful."),
    "divertido": ("medio", "he leans back a little with relaxed shoulders and his free left hand open to the side, amused."),
    "quieto": ("medio", "he stands straight and still, holding the microphone near his chest with both gloved hands."),
}
# plano → (alto de la cabeza / alto del cuadro, centro x de la cabeza, arriba de la cabeza, zoom y desenfoque del fondo)
PLANOS = {"medio": (0.30, 0.50, 0.10, 1.0, 3), "cerca": (0.46, 0.50, 0.08, 1.35, 9), "lado": (0.36, 0.60, 0.09, 1.2, 6)}

ESCUCHA = (
    "A live-action horror host with a carved orange pumpkin head, glowing violet eyes and black headphones "
    "listens in silence inside a candle-lit crypt, holding his microphone. His carved mouth stays closed. "
    "He breathes slowly and tilts his head a little, attentive, as if listening to a story. "
    "Candles flicker in the background. Static camera, cinematic, sharp focus."
)
DETALLES_QWEN = {
    "microfono": "Show an extreme close-up of his black gloved right hand holding the black studio microphone, "
                 "in a dark stone crypt lit by warm candles, shallow depth of field.",
    "auriculares": "Show an extreme close-up of the side of his pumpkin head with the black headphones, "
                   "in a dark stone crypt lit by warm candles, shallow depth of field.",
}
VELAS = (
    "A real cinematic close-up photograph of a group of old melted candles burning on a stone ledge inside "
    "an ancient crypt at night, wax dripping, warm orange flames, a faint violet glow in the dark background, "
    "shallow depth of field, film grain."
)


# ── poses ────────────────────────────────────────────────────────────────────
def luz_de_cripta(fig: Image.Image, m: Image.Image) -> Image.Image:
    """La misma luz que los planos de S0v: más oscura y tibia, con un borde violeta de atrás."""
    fig = ImageEnhance.Brightness(fig).enhance(0.88)
    tibia = ImageChops.multiply(fig, Image.new("RGB", fig.size, (255, 232, 205)))
    borde = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(5)))
    return Image.composite(ImageChops.screen(tibia, Image.new("RGB", fig.size, (80, 40, 120))), tibia,
                           borde.point(lambda v: v // 2))


def ubicar(fig: Image.Image, plano: str) -> tuple[float, tuple[int, int], tuple[float, float, float, float]]:
    """Escala, dónde se pega la figura y la caja de la cabeza en el cuadro. La cabeza se mide en la
    pose sobre fondo gris: en la cripta, las velas también son naranjas."""
    x0, y0, x1, y1 = A.zonas(fig).cabeza
    alto, cx, arriba, _, _ = PLANOS[plano]
    e = alto * H / (y1 - y0)
    px, py = round(W * cx - (x0 + x1) / 2 * e), round(H * arriba - y0 * e)
    return e, (px, py), (px + x0 * e, py + y0 * e, px + x1 * e, py + y1 * e)


def cabeza_en_cuadro(crudo: Path, plano: str) -> tuple[float, float, float, float]:
    return ubicar(Image.open(crudo).convert("RGB"), plano)[2]


def componer(pose: Path, mascara: Path, plano: str, cripta: Path = CRIPTA) -> Image.Image:
    """La pose en la cripta, ubicada por el tamaño y el lugar de la cabeza (lo naranja)."""
    fig = Image.open(pose).convert("RGB")
    m = Image.open(mascara).convert("L").resize(fig.size).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    e, pos, _ = ubicar(fig, plano)
    fig = luz_de_cripta(fig, m)
    _, _, _, z, b = PLANOS[plano]
    f = fig.resize((round(fig.width * e), round(fig.height * e)), Image.Resampling.LANCZOS)
    mm = m.resize(f.size, Image.Resampling.LANCZOS)
    fondo = ImageOps.fit(Image.open(cripta).convert("RGB"), (round(W * z), round(H * z)), Image.Resampling.LANCZOS)
    fx, fy = (fondo.width - W) // 2, (fondo.height - H) // 3
    fondo = ImageEnhance.Brightness(fondo.crop((fx, fy, fx + W, fy + H)).filter(ImageFilter.GaussianBlur(b))).enhance(0.8)
    fondo.paste(f, pos, mm)
    return fondo


async def poses(c) -> None:
    d = OUT / "poses"
    d.mkdir(parents=True, exist_ok=True)
    for clave, (plano, pose) in POSES.items():
        for s in SEMILLAS:
            crudo, masc = d / f"{clave}_s{s}_crudo.png", d / f"{clave}_s{s}_mascara.png"
            if not crudo.exists():
                await c.correr("boceto_a_imagen", {"prompt": POSE.format(pose=pose), "semilla": s}, {"boceto": FIGURA}, crudo)
            if not masc.exists():
                await c.correr("recortar", {}, {"imagen": crudo}, masc)
            p = componer(crudo, masc, plano)
            p.save(d / f"{clave}_s{s}.png")
            p.resize((832, 448), Image.Resampling.LANCZOS).save(d / f"{clave}_s{s}_ltx.png")  # la entrada de LTX
            print("pose", clave, s, flush=True)


# ── los ojos ─────────────────────────────────────────────────────────────────
def ojos(base: Path, cabeza: tuple[float, float, float, float]) -> None:
    """Encender: oscuridad, los ojos titilan y prenden, la cara aparece apenas con su luz.
    Apagar: al revés, y negro. 1920 × 1080 a 24, sin sonido (el FX lo eligen los chicos)."""
    im = Image.open(base).convert("RGB").resize((1920, 1080), Image.Resampling.LANCZOS)
    # solo la franja de los ojos dentro de la cabeza: el violeta de la capa y del cuello no cuenta
    k = 1920 / W
    x0, y0, x1, y1 = (v * k for v in cabeza)
    caja = Image.new("L", im.size, 0)
    caja.paste(255, (int(x0 + (x1 - x0) * 0.08), int(y0 + (y1 - y0) * 0.22), int(x1 - (x1 - x0) * 0.08), int(y0 + (y1 - y0) * 0.62)))
    brillo = ImageChops.multiply(A.violeta(im), caja).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(2))
    halo = brillo.filter(ImageFilter.GaussianBlur(28))
    I = np.asarray(im, dtype=np.float32)
    B = np.asarray(brillo, dtype=np.float32)[..., None] / 255
    Hl = np.asarray(halo, dtype=np.float32)[..., None] / 255
    viol = np.array([200, 110, 255], dtype=np.float32)

    def cuadro(ojo: float, cara: float) -> Image.Image:
        """Los ojos son los de la imagen (sus propios píxeles, nada encima): primero se ven solos y
        después aparece el resto; con la cara entera el cuadro es la imagen tal cual. Un halo
        apenas mientras titilan, que se va a cero cuando aparece la cara."""
        f = I * np.maximum(cara, B * ojo) + viol * Hl * ojo * 0.35 * (1 - cara)
        return Image.fromarray(np.clip(f, 0, 255).astype(np.uint8))

    rnd = np.random.default_rng(5)
    enc = [(0.0, 0.0)] * 12  # medio segundo de negro
    enc += [(v, 0.0) for v in (0.3, 0.0, 0.0, 0.6, 0.1, 0.0, 0.9, 0.4)]  # titila
    enc += [(1.0, min(1.0, k / 30)) for k in range(36)]  # prende y la cara aparece
    enc += [(1.0, 1.0)] * 12  # la imagen tal cual
    apa = [(1.0, 1.0)] * 12
    apa += [(1 - k / 18, max(0.0, 1 - k / 12)) for k in range(18)]
    apa += [(v, 0.0) for v in (0.3, 0.0, 0.15, 0.0)] + [(0.0, 0.0)] * 12
    from s2c_titulos import escribir

    import s2c_titulos as T

    T.W, T.H = 1920, 1080
    escribir([cuadro(o, c) for o, c in enc], OUT / "ojos_se_encienden.mp4")
    escribir([cuadro(o, c) for o, c in apa], OUT / "ojos_se_apagan.mp4")


def entrada_ltx(clave: str) -> Path:
    """La pose elegida con la cripta elegida (s4_eleccion.yaml), o la primera semilla."""
    elegida = OUT / "elegidas" / f"{clave}_ltx.png"
    return elegida if elegida.exists() else OUT / "poses" / f"{clave}_s{SEMILLAS[0]}_ltx.png"


# ── escucha ──────────────────────────────────────────────────────────────────
async def escucha(c) -> None:
    sil = OUT / "silencio.wav"
    ff("-f", "lavfi", "-i", f"anullsrc=r={A.SR}:cl=mono", "-t", 4, "-sample_fmt", "s16", sil)
    for clave in ("quieto", "costado"):
        crudo = OUT / f"escucha_{clave}_crudo.mp4"
        if not crudo.exists():
            extra = " Seen from the side, his face turned toward the camera." if clave == "costado" else ""
            r = await c.clip("ltx", {"prompt": ESCUCHA + extra, "segundos": 4.0, "ancho_1": 416, "alto_1": 224,
                                     "cuadros": V2.cuadros_ltx(4.0), "semilla": 11, "prefijo": f"spec830/s4_escucha_{clave}"},
                             {"imagen": entrada_ltx(clave), "audio": sil}, crudo)
            print("escucha", clave, r, flush=True)
        # loop ida y vuelta: 8 s que se pueden repetir sin salto
        ff("-i", crudo, "-an", "-filter_complex",
           "[0:v]scale=-2:1080:flags=lanczos,crop=1920:1080,fps=24,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1[v]",
           "-map", "[v]", "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p", OUT / f"escucha_{clave}_loop.mp4")


# ── detalles ─────────────────────────────────────────────────────────────────
async def detalles(c) -> None:
    d = OUT / "detalles"
    d.mkdir(parents=True, exist_ok=True)
    for clave, txt in DETALLES_QWEN.items():
        for s in SEMILLAS:
            dest = d / f"{clave}_s{s}.png"
            if not dest.exists():
                await c.correr("boceto_a_imagen", {"prompt": POSE.format(pose=txt), "semilla": s}, {"boceto": FIGURA}, dest)
                print("detalle", clave, s, flush=True)
    gris = S0 / "base.png"
    for s in SEMILLAS:
        dest = d / f"velas_s{s}.png"
        if not dest.exists():
            await c.correr("foto_img2img", {"prompt": VELAS, "semilla": s, "cambio": 1.0}, {"imagen": gris}, dest)
            print("detalle velas", s, flush=True)


async def main(etapas: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    c = A.ClienteVideo()
    tiempos = {}
    for e in etapas:
        t0 = time.time()
        if e == "ojos":
            p = OUT / "poses" / f"senala_s{SEMILLAS[0]}"
            elegida = OUT / "elegidas" / "senala.png"  # con la cripta elegida (s4_eleccion.yaml)
            ojos(elegida if elegida.exists() else p.with_suffix(".png"), cabeza_en_cuadro(Path(f"{p}_crudo.png"), "cerca"))
        else:
            await c.liberar()
            await {"poses": poses, "escucha": escucha, "detalles": detalles}[e](c)
        tiempos[e] = round(time.time() - t0)
    await c.liberar()
    print(json.dumps(tiempos), flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or ["poses", "ojos", "escucha", "detalles"]))
