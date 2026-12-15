"""Spec-890 §9 (J7): lo que tapa a la criatura sale de lo que escribió Yael. Python divide el boceto
del lugar en zonas (sus bocetos son planos de color separados por línea negra) y la IA local, leyendo
«Qué está haciendo», dice cuáles quedan delante de la criatura."""

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from pydantic import BaseModel

from src.application.services.authoring.structured_llm import generate_structured
from src.application.services.miniatura.textos import ROLE, boceto_para_la_ia

AQUI = Path(__file__).parent
CHICO = (640, 360)


class _Zona(BaseModel):
    numero: int
    que_es: str
    delante: bool


class _Zonas(BaseModel):
    zonas: list[_Zona]
    lugar: str


def zonas(boceto_esc: Image.Image, linea: int = 14, minimo: float = 0.004):
    """Etiquetas (L, 1..n) de las zonas planas separadas por la línea negra; 0 = línea o zona chica."""
    g = boceto_esc.convert("L").resize(CHICO)
    et = g.point(lambda v: 255 if v < linea else 0).filter(ImageFilter.MaxFilter(3))
    w, h = CHICO
    n = 0
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            if et.getpixel((x, y)) == 0 and n < 250:
                n += 1
                ImageDraw.floodfill(et, (x, y), n, thresh=0)
    hist = et.histogram()
    buenas = [k for k in range(1, n + 1) if hist[k] >= minimo * w * h]
    mapa = {k: i + 1 for i, k in enumerate(buenas)}
    return et.point(lambda v: mapa.get(v, 0)), len(buenas)


def mascara(et: Image.Image, numeros: list[int], tam) -> Image.Image:
    m = et.point(lambda v: 255 if v in numeros else 0)
    return m.filter(ImageFilter.MaxFilter(5)).resize(tam)


def lamina(boceto_esc: Image.Image, et: Image.Image, n: int, sil: Image.Image) -> Image.Image:
    base = boceto_esc.convert("RGB").resize(CHICO)
    im = base.copy()
    tintes = [
        (230, 80, 80),
        (80, 160, 240),
        (250, 200, 60),
        (90, 200, 120),
        (200, 110, 230),
        (250, 140, 40),
        (60, 210, 210),
        (240, 120, 180),
    ]
    for k in range(1, n + 1):  # cada zona con su color, para que la IA vea dónde empieza y termina
        tinte = Image.blend(base, Image.new("RGB", CHICO, tintes[(k - 1) % len(tintes)]), 0.45)
        im = Image.composite(tinte, im, et.point(lambda v, k=k: 255 if v == k else 0))
    d = ImageDraw.Draw(im)
    f = ImageFont.load_default(size=40)
    for k in range(1, n + 1):
        m = et.point(lambda v, k=k: 255 if v == k else 0).filter(ImageFilter.MinFilter(15))
        caja = m.getbbox() or et.point(lambda v, k=k: 255 if v == k else 0).getbbox()
        if not caja:
            continue
        cx, cy = (caja[0] + caja[2]) // 2, (caja[1] + caja[3]) // 2
        if m.getpixel((cx, cy)) == 0:  # el centro de la caja cae afuera: el primer punto adentro
            cx, cy = next(
                (
                    (x, y)
                    for y in range(caja[1], caja[3], 3)
                    for x in range(caja[0], caja[2], 3)
                    if m.getpixel((x, y))
                ),
                (cx, cy),
            )
        d.text(
            (cx, cy),
            str(k),
            fill=(255, 255, 255),
            font=f,
            anchor="mm",
            stroke_width=5,
            stroke_fill=(0, 0, 0),
        )
    borde = ImageChops.subtract(
        sil.resize(CHICO).filter(ImageFilter.MaxFilter(5)), sil.resize(CHICO)
    )
    im.paste((255, 255, 255), mask=borde.point(lambda v: 255 if v > 60 else 0))
    return im


async def que_tapa(
    llm,
    boceto_esc,
    sil,
    storyboard_png: Path,
    lugar: str,
    accion: str,
    carpeta: Path,
    rol: str = ROLE,
):
    et, n = zonas(boceto_esc)
    lam = lamina(boceto_esc, et, n, sil)
    lam_p = carpeta / "zonas.jpg"
    lam.save(lam_p, quality=92)
    prompt = (AQUI / "prompts" / "que_tapa.md").read_text().format(lugar=lugar, accion=accion)
    r, _ = await generate_structured(
        llm,
        role=rol,
        prompt=prompt,
        system_prompt="",
        output=_Zonas,
        images=[boceto_para_la_ia(lam_p), boceto_para_la_ia(storyboard_png)],
    )
    return et, r.zonas, r.lugar
