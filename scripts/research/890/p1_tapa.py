# ruff: noqa: N803, N806  (spike: C y D son la carpeta de salida)
"""Spec-890 P1a: lo que tapa, con cualquier trazo. La IA (GPT, solo texto) marca con una caja cada cosa
que, según lo que escribió la autora, queda delante de la figura; SAM ViT-B la recorta en el boceto.
Salida: tmp/890/p1/<historia>/ (máscara, lámina para juzgar)."""

import asyncio
import json
import sqlite3
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent))
from storyboard import silueta_general  # noqa: E402

from src.application.services.authoring.structured_llm import generate_structured  # noqa: E402
from src.application.services.miniatura.textos import boceto_para_la_ia  # noqa: E402
from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402
from src.infrastructure.factories import LLMFactory  # noqa: E402

AQUI = Path(__file__).parent
TAM = (1280, 720)
OUT = Path("tmp/890/p1")
RECETA = "sam3"  # ronda 3 (la 1 fue "sam_caja", la 2 "sam_punto")
ROL = "consultor"


class _Cosa(BaseModel):
    cosa: str
    caja: list[int]
    punto: list[int]


class _Tapa(BaseModel):
    tapa: list[_Cosa]


def historias() -> dict:
    """nombre → (carpeta de bocetos, input)."""
    h = {
        "excursionistas": (
            Path("data/prod/miniaturas/c28b2c74-27d9-4e94-8544-a98e764fb50d"),
            json.loads(Path("tmp/890/prod_thumbnail.json").read_text())["input"],
        )
    }
    db = sqlite3.connect("file:data/dev/stories.db?mode=ro", uri=True)
    for n, sid in (
        ("conejita", "15c4ead7-aa0f-4f35-9e1a-31bb007f8524"),
        ("monte", "7c1518a2-4091-467a-8837-5b645e00000d"),
        ("peter", "598a3b1d-75ff-4e6b-bae4-4db465468fbf"),
    ):
        d = json.loads(
            db.execute("select data from thumbnail where story_id=?", (sid,)).fetchone()[0]
        )
        h[n] = (Path("data/dev/miniaturas") / sid, d["input"])
    return h


async def lo_que_tapa(llm, c, base: Path, i: dict, D: Path) -> tuple[Image.Image, list]:
    """La máscara (L, TAM) de lo que queda delante de la figura, y lo que marcó la IA."""
    fig_b, esc_b = (
        Image.open(base / "bocetos/personaje.png"),
        Image.open(base / "bocetos/escenario.png"),
    )
    sil = silueta_general(fig_b, TAM)
    entero = Image.composite(
        fig_b.convert("RGB").resize(TAM), esc_b.convert("RGB").resize(TAM), sil
    )
    entero_p = D / "storyboard_entero.png"
    entero.save(entero_p)
    esc_p = D / "boceto_lugar.png"
    esc_b.convert("RGB").resize(TAM).save(esc_p)
    prompt = (
        (AQUI / "prompts/tapa_cajas.md")
        .read_text()
        .format(
            como_es=i["figure_description"],
            accion=i.get("figure_action") or "-",
            lugar=i["place_description"],
        )
    )
    r, _ = await generate_structured(
        llm,
        role=ROL,
        prompt=prompt,
        system_prompt="",
        output=_Tapa,
        images=[boceto_para_la_ia(esc_p), boceto_para_la_ia(entero_p)],
    )
    delante = Image.new("L", TAM, 0)
    for k, cosa in enumerate(r.tapa):
        x0, y0, x1, y1 = [v * (TAM[j % 2]) // 1000 for j, v in enumerate(cosa.caja)]
        px, py = cosa.punto[0] * TAM[0] // 1000, cosa.punto[1] * TAM[1] // 1000
        valores = {
            "texto": cosa.cosa,
            "x": x0,
            "y": y0,
            "ancho": max(1, x1 - x0),
            "alto": max(1, y1 - y0),
            "puntos": json.dumps([{"x": px, "y": py}]),
        }
        m = await c.correr_video(
            RECETA, valores, {"boceto": esc_p}, D / f"sam_{k}.png", AQUI / "workflows"
        )
        delante = ImageChops.lighter(delante, Image.open(m).convert("L").resize(TAM))
    return delante, [x.model_dump() for x in r.tapa]


def lamina(base: Path, delante: Image.Image, tapa: list) -> Image.Image:
    esc = Image.open(base / "bocetos/escenario.png").convert("RGB").resize(TAM)
    rojo = Image.blend(esc, Image.new("RGB", TAM, (230, 40, 40)), 0.55)
    im = Image.composite(rojo, esc, delante)
    d = ImageDraw.Draw(im)
    for cosa in tapa:
        x0, y0, x1, y1 = [v * (TAM[j % 2]) // 1000 for j, v in enumerate(cosa["caja"])]
        d.rectangle((x0, y0, x1, y1), outline=(255, 220, 0), width=4)
        d.text((x0 + 6, y0 + 6), cosa["cosa"], fill=(255, 220, 0))
        if "punto" in cosa:
            px, py = cosa["punto"][0] * TAM[0] // 1000, cosa["punto"][1] * TAM[1] // 1000
            d.ellipse((px - 9, py - 9, px + 9, py + 9), fill=(0, 255, 120))
    sil = silueta_general(Image.open(base / "bocetos/personaje.png"), TAM)
    borde = ImageChops.subtract(
        sil.filter(__import__("PIL.ImageFilter").ImageFilter.MaxFilter(5)), sil
    )
    im.paste((255, 255, 255), mask=borde.point(lambda v: 255 if v > 60 else 0))
    return im


async def main() -> None:
    llm = LLMFactory.get_provider()
    c = ComfyClient(timeout=3600)
    for n, (base, i) in historias().items():
        if sys.argv[1:] and n not in sys.argv[1:]:
            continue
        D = OUT / n
        D.mkdir(parents=True, exist_ok=True)
        delante, tapa = await lo_que_tapa(llm, c, base, i, D)
        delante.save(D / "delante.png")
        (D / "tapa.json").write_text(json.dumps(tapa, indent=1, ensure_ascii=False))
        lamina(base, delante, tapa).save(D / "lamina.jpg", quality=90)
        print(n, tapa, flush=True)
    await c.liberar()


if __name__ == "__main__":
    asyncio.run(main())
