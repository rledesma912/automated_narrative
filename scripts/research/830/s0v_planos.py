"""Spike del intro: los planos de partida (la figura de la lámina tal cual sobre la cripta)."""
from pathlib import Path
from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps

S = Path(__file__).parent / "salidas/s0v"
W, H = 1664, 896
fig = Image.open(S / "figura.png").convert("RGB")
m = Image.open(S / "figura_m.png").convert("L").resize(fig.size).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
cripta = Image.open(S / "cripta_11.png").convert("RGB")
# la luz de la cripta sobre la figura: un poco más oscura y tibia, con un borde violeta de atrás
fig = ImageEnhance.Brightness(fig).enhance(0.88)
tibia = ImageChops.multiply(fig, Image.new("RGB", fig.size, (255, 232, 205)))
borde = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(5)))
fig = Image.composite(ImageChops.screen(tibia, Image.new("RGB", fig.size, (80, 40, 120))), tibia, borde.point(lambda v: v // 2))
# cabeza en la figura (1280 × 1440): x 430–880, y 20–470
PLANOS = {  # escala de la figura, dónde cae el centro de la cara (fracción del cuadro), zoom y desenfoque del fondo
    "medio": (0.92, (0.50, 0.33), 1.0, 3),
    "cerca": (1.62, (0.50, 0.47), 1.35, 9),
    "lado": (1.28, (0.60, 0.42), 1.2, 6),
}
for n, (e, (fx, fy), z, b) in PLANOS.items():
    f = fig.resize((round(fig.width * e), round(fig.height * e)), Image.Resampling.LANCZOS)
    mm = m.resize(f.size, Image.Resampling.LANCZOS)
    fondo = ImageOps.fit(cripta, (round(W * z), round(H * z)), Image.Resampling.LANCZOS)
    x0, y0 = (fondo.width - W) // 2, (fondo.height - H) // 3
    fondo = fondo.crop((x0, y0, x0 + W, y0 + H)).filter(ImageFilter.GaussianBlur(b))
    fondo = ImageEnhance.Brightness(fondo).enhance(0.8)
    fondo.paste(f, (round(W * fx - 655 * e), round(H * fy - 270 * e)), mm)
    fondo.resize((832, 448), Image.Resampling.LANCZOS).save(S / f"plano_{n}.png")
