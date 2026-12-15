# ruff: noqa: N803, N806  (spike: C y D son la carpeta de salida)
"""Spec-890 P1, ronda 4: la IA nombra las cosas del lugar → SAM 3 las recorta por su nombre → se pintan
numeradas → la IA elige las que tapan, tres veces, gana la mayoría. Salida: tmp/890/p1/<historia>/."""

import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent))
from p1_tapa import historias  # noqa: E402
from storyboard import silueta_general  # noqa: E402

from src.application.services.authoring.structured_llm import generate_structured  # noqa: E402
from src.application.services.miniatura.textos import boceto_para_la_ia  # noqa: E402
from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402
from src.infrastructure.factories import LLMFactory  # noqa: E402

AQUI = Path(__file__).parent
TAM = (1280, 720)
OUT = Path("tmp/890/p1")
ROL = "consultor"
VOTOS = 3
TINTES = [
    (230, 80, 80),
    (80, 160, 240),
    (250, 200, 60),
    (90, 200, 120),
    (200, 110, 230),
    (250, 140, 40),
    (60, 210, 210),
    (240, 120, 180),
    (150, 150, 255),
    (180, 220, 90),
]


class _Cosas(BaseModel):
    cosas: list[str]


class _Elegidas(BaseModel):
    tapan: list[int]


def lamina(
    esc: Image.Image, mascaras: list[tuple[str, Image.Image]], sil: Image.Image
) -> Image.Image:
    im = esc.copy()
    for k, (_, m) in enumerate(mascaras):
        tinte = Image.blend(esc, Image.new("RGB", TAM, TINTES[k % len(TINTES)]), 0.5)
        im = Image.composite(tinte, im, m.point(lambda v: 255 if v > 127 else 0))
    d = ImageDraw.Draw(im)
    f = ImageFont.load_default(size=40)
    for k, (_, m) in enumerate(mascaras):
        adentro = m.point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.MinFilter(21))
        caja = adentro.getbbox() or m.getbbox()
        if not caja:
            continue
        cx, cy = (caja[0] + caja[2]) // 2, (caja[1] + caja[3]) // 2
        if adentro.getpixel((cx, cy)) == 0:
            cx, cy = next(
                (
                    (x, y)
                    for y in range(caja[1], caja[3], 4)
                    for x in range(caja[0], caja[2], 4)
                    if adentro.getpixel((x, y))
                ),
                (cx, cy),
            )
        d.text(
            (cx, cy),
            str(k + 1),
            fill="white",
            font=f,
            anchor="mm",
            stroke_width=5,
            stroke_fill="black",
        )
    borde = ImageChops.subtract(sil.filter(ImageFilter.MaxFilter(5)), sil)
    im.paste((255, 255, 255), mask=borde.point(lambda v: 255 if v > 60 else 0))
    return im


async def una(llm, c, base: Path, i: dict, D: Path) -> dict:
    fig_b, esc_b = (
        Image.open(base / "bocetos/personaje.png"),
        Image.open(base / "bocetos/escenario.png"),
    )
    esc = esc_b.convert("RGB").resize(TAM)
    esc_p = D / "boceto_lugar.png"
    esc.save(esc_p)
    sil = silueta_general(fig_b, TAM)
    entero_p = D / "storyboard_entero.png"
    Image.composite(fig_b.convert("RGB").resize(TAM), esc, sil).save(entero_p)
    # 1. nombrar
    r, _ = await generate_structured(
        llm,
        role=ROL,
        prompt=(AQUI / "prompts/nombrar.md").read_text().format(lugar=i["place_description"]),
        system_prompt="",
        output=_Cosas,
        images=[boceto_para_la_ia(esc_p)],
    )
    # 2. SAM 3 por nombre
    mascaras = []
    for k, cosa in enumerate(r.cosas[:10]):
        p = await c.correr_video(
            "sam3_texto", {"texto": cosa}, {"boceto": esc_p}, D / f"sam_{k}.png", AQUI / "workflows"
        )
        m = Image.open(p).convert("L").resize(TAM)
        if m.point(lambda v: 255 if v > 127 else 0).getbbox():
            mascaras.append((cosa, m))
    # 3. numeradas → la IA elige, 3 veces
    lam_p = D / "zonas.jpg"
    lamina(esc, mascaras, sil).save(lam_p, quality=92)
    cosas = "; ".join(f"{k + 1}: {n}" for k, (n, _) in enumerate(mascaras))
    prompt = (
        (AQUI / "prompts/elegir_zonas.md")
        .read_text()
        .format(
            cosas=cosas,
            como_es=i["figure_description"],
            accion=i.get("figure_action") or "-",
            lugar=i["place_description"],
        )
    )
    votos = []
    for _ in range(VOTOS):
        e, _ = await generate_structured(
            llm,
            role=ROL,
            prompt=prompt,
            system_prompt="",
            output=_Elegidas,
            images=[boceto_para_la_ia(lam_p), boceto_para_la_ia(entero_p)],
        )
        votos.append(sorted(set(e.tapan)))
    cuenta = Counter(n for v in votos for n in v)
    elegidas = sorted(n for n, k in cuenta.items() if k * 2 > VOTOS and 1 <= n <= len(mascaras))
    delante = Image.new("L", TAM, 0)
    for n in elegidas:
        delante = ImageChops.lighter(delante, mascaras[n - 1][1])
    delante.save(D / "delante.png")
    rojo = Image.composite(
        Image.blend(esc, Image.new("RGB", TAM, (230, 40, 40)), 0.55), esc, delante
    )
    borde = ImageChops.subtract(sil.filter(ImageFilter.MaxFilter(5)), sil)
    rojo.paste((255, 255, 255), mask=borde.point(lambda v: 255 if v > 60 else 0))
    rojo.save(D / "lamina.jpg", quality=90)
    return {"cosas": [n for n, _ in mascaras], "votos": votos, "elegidas": elegidas}


async def main() -> None:
    llm = LLMFactory.get_provider()
    c = ComfyClient(timeout=3600)
    for n, (base, i) in historias().items():
        D = OUT / n
        D.mkdir(parents=True, exist_ok=True)
        res = await una(llm, c, base, i, D)
        (D / "tapa.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        print(n, res, flush=True)
    await c.liberar()


if __name__ == "__main__":
    asyncio.run(main())
