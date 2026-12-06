"""S2c: ¿Python hace bien la máquina de escribir y el glitch? (Spec-830 §3.1, S2; sin GPU).

- La cortina de entrada: la cripta (con un acercamiento lento) y el título letra por letra, con cursor.
- El título solo, con transparencia (MOV con PNG): para la pista de títulos de DaVinci.
- El glitch: un clip de ~0,4 s que va de la cortina a la primera toma (franjas corridas, colores separados).
- El borrador: cortina → glitch → el intro de S2b, con la voz después de la cortina.
Fuente: IBM Plex Mono (OFL, ya en assets/fonts); la de verdad la eligen los chicos del banco.
Sin sonido en la cortina: los FX los eligen ellos del banco (todavía vacío).

    uv run --with numpy python scripts/research/830/s2c_titulos.py
"""
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI)]
from s1b_guia import dura, ff  # noqa: E402

OUT = AQUI / "salidas/s2c"
W, H, FPS = 1920, 1080, 24
FUENTE = RAIZ / "assets/fonts/IBMPlexMono-Medium.ttf"
TITULO = "El monte prohibido"
ARRIBA = "La Calabaza de la Cripta presenta"
POR_LETRA = 0.09  # segundos
VIOLETA = (190, 95, 255)
INTRO = AQUI / "salidas/s2b/intro_el_monte_prohibido_para_davinci/intro_el_monte_prohibido.mp4"


def fondo() -> Image.Image:
    img = Image.open(AQUI / "salidas/s0v/cripta_11.png").convert("RGB").resize((W, H), Image.LANCZOS)
    return Image.eval(img, lambda v: int(v * 0.7))  # más oscuro, para que se lea el título


def capa_texto(n_letras: int, cursor: bool, arriba: float) -> Image.Image:
    """El texto con transparencia: `arriba` (0–1) es cuánto se ve la línea de arriba."""
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    grande = ImageFont.truetype(str(FUENTE), 112)
    chica = ImageFont.truetype(str(FUENTE), 44)
    ancho = d.textlength(TITULO, font=grande)
    x0, y0 = (W - ancho) / 2, H * 0.52
    if arriba > 0:
        a = int(255 * arriba)
        wa = d.textlength(ARRIBA, font=chica)
        d.text(((W - wa) / 2, y0 - 90), ARRIBA, font=chica, fill=(*VIOLETA, a))
    texto = TITULO[:n_letras]
    d.text((x0, y0), texto, font=grande, fill=(240, 232, 220, 255))
    if cursor:
        xc = x0 + d.textlength(texto, font=grande) + 6
        d.rectangle([xc, y0 + 14, xc + 52, y0 + 128], fill=(*VIOLETA, 230))
    # un halo violeta detrás de las letras
    halo = capa.filter(ImageFilter.GaussianBlur(14))
    r, g, b, alfa = halo.split()
    tinte = Image.merge("RGBA", (r.point(lambda _: VIOLETA[0]), g.point(lambda _: VIOLETA[1]),
                                 b.point(lambda _: VIOLETA[2]), alfa.point(lambda v: int(v * 0.6))))
    return Image.alpha_composite(tinte, capa)


def cortina_cuadros() -> list[tuple[Image.Image, Image.Image]]:
    """(cuadro con fondo, capa de texto) para cada cuadro de la cortina."""
    base = fondo()
    escribir = len(TITULO) * POR_LETRA
    total = 0.6 + escribir + 1.4
    rnd = random.Random(7)
    pausas = [POR_LETRA * rnd.uniform(0.6, 1.5) for _ in TITULO]  # el ritmo irregular de una máquina
    tiempos = np.cumsum([0.6, *pausas])
    out = []
    n = round(total * FPS)
    for k in range(n):
        t = k / FPS
        letras = int(np.searchsorted(tiempos, t, side="right")) - 1
        letras = max(0, min(len(TITULO), letras))
        cursor = letras < len(TITULO) or int(t * 2.5) % 2 == 0
        arriba = min(1.0, max(0.0, (t - 0.1) / 0.5))
        z = 1 + 0.05 * t / total  # acercamiento lento
        cw, ch = int(W / z), int(H / z)
        cuadro = base.crop(((W - cw) // 2, (H - ch) // 2, (W + cw) // 2, (H + ch) // 2)).resize((W, H), Image.BILINEAR)
        texto = capa_texto(letras, cursor, arriba)
        out.append((Image.alpha_composite(cuadro.convert("RGBA"), texto).convert("RGB"), texto))
    return out


def glitch(a: Image.Image, b: Image.Image, n: int = 10, semilla: int = 3) -> list[Image.Image]:
    """De `a` a `b` en n cuadros: franjas corridas, colores separados y ruido; el pico en el medio."""
    rnd = np.random.default_rng(semilla)
    A, B = np.asarray(a.convert("RGB")).copy(), np.asarray(b.convert("RGB")).copy()
    out = []
    for k in range(n):
        f = (A if k < n / 2 else B).copy()
        fuerza = 1 - abs((k + 0.5) / n - 0.5) * 2  # 0 → 1 → 0
        d = int(4 + 36 * fuerza)
        f[:, :, 0] = np.roll(f[:, :, 0], -d, axis=1)  # rojo a la izquierda
        f[:, :, 2] = np.roll(f[:, :, 2], d, axis=1)  # azul a la derecha
        for _ in range(int(4 + 14 * fuerza)):
            y = int(rnd.integers(0, H - 10))
            alto = int(rnd.integers(6, 70))
            corre = int(rnd.integers(-160, 160) * fuerza)
            f[y : y + alto] = np.roll(f[y : y + alto], corre, axis=1)
            if rnd.random() < 0.25 * fuerza:  # una franja violeta
                f[y : y + alto] = (f[y : y + alto] * 0.4 + np.array(VIOLETA) * 0.6).astype(np.uint8)
        ruido = rnd.integers(0, int(1 + 50 * fuerza), size=(H, W, 1), dtype=np.uint8)
        f = np.clip(f.astype(np.int16) + ruido - int(25 * fuerza), 0, 255).astype(np.uint8)
        f[::3] = (f[::3] * (1 - 0.25 * fuerza)).astype(np.uint8)  # líneas de barrido
        out.append(Image.fromarray(f))
    return out


def escribir(cuadros: list[Image.Image], destino: Path, alfa: bool = False) -> None:
    modo = "rgba" if alfa else "rgb24"
    codec = ["-c:v", "png", "-pix_fmt", "rgba"] if alfa else ["-c:v", "libx264", "-crf", 14, "-pix_fmt", "yuv420p"]
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", modo, "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", *map(str, codec), str(destino)], stdin=subprocess.PIPE)
    for c in cuadros:
        p.stdin.write(c.convert("RGBA" if alfa else "RGB").tobytes())
    p.stdin.close()
    assert p.wait() == 0, destino


def primer_cuadro(video: Path) -> Image.Image:
    png = OUT / "primer_cuadro.png"
    ff("-i", video, "-frames:v", 1, "-vf", f"scale={W}:{H}", png)
    return Image.open(png).convert("RGB")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cortina = cortina_cuadros()
    escribir([c for c, _ in cortina], OUT / "cortina_titulo.mp4")
    escribir([t for _, t in cortina], OUT / "titulo_alfa.mov", alfa=True)
    trans = glitch(cortina[-1][0], primer_cuadro(INTRO))
    escribir(trans, OUT / "glitch.mp4")
    # El borrador: cortina → glitch → el intro; la voz arranca después de la cortina y el glitch.
    antes = (len(cortina) + len(trans)) / FPS
    lista = OUT / "lista.txt"
    lista.write_text("".join(f"file '{(OUT / n).resolve()}'\n" for n in ("cortina_titulo.mp4", "glitch.mp4")))
    ff("-f", "concat", "-safe", 0, "-i", lista, "-c", "copy", OUT / "cortina_y_glitch.mp4")
    ms = int(antes * 1000)
    ff("-i", OUT / "cortina_y_glitch.mp4", "-i", INTRO,
       "-filter_complex", f"[0:v][1:v]concat=n=2:v=1:a=0[v];[1:a]adelay={ms}|{ms}[a]",
       "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", OUT / "borrador_intro.mp4")
    print({"cortina_s": round(len(cortina) / FPS, 2), "glitch_s": round(len(trans) / FPS, 2),
           "borrador_s": round(dura(OUT / "borrador_intro.mp4"), 2)}, flush=True)


if __name__ == "__main__":
    main()
