# ruff: noqa: N803, N806  (spike: C y D son la carpeta de salida)
"""Spec-890 P2: la luz la elige la autora (§11.7) y el lugar solo nombra lo dibujado (sin luna inventada).
Lo que tapa queda fijo, tomado de P1 (solo para juzgar la luz). Salida: tmp/890/p2/<historia>_<luz>/."""

import asyncio
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageOps, ImageStat
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent))
from h_storyboard import WF, nitidez  # noqa: E402
from p1_tapa import historias  # noqa: E402
from storyboard import silueta_general  # noqa: E402

from src.application.services.authoring.structured_llm import generate_structured  # noqa: E402
from src.application.services.miniatura import imagen as im_  # noqa: E402
from src.application.services.miniatura.arte import arte  # noqa: E402
from src.application.services.miniatura.textos import boceto_para_la_ia  # noqa: E402
from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402
from src.infrastructure.factories import LLMFactory  # noqa: E402

A = arte()
AQUI = Path(__file__).parent
TAM = (1280, 720)
OUT = Path("tmp/890/p2")
LUCES = {
    # P1 ronda 4: «the only light… no light source» dejaba la abertura negra (sin el bosque): r6 lo veía
    "oscuro": (
        "A faint cold glow from the night sky softly lights the scene, enough to see what is outside and in the "
        "background; there is no moon and no lamp in view."
    ),
    "luna": "Cold moonlight lights the scene; the moon itself appears only if it is drawn in the first image.",
    "atras": (
        "Backlit: a dim cold light comes from behind the figure, outside, so the figure stands out as a dark "
        "silhouette, and the part of it covered by cloth or a wall shows through as a soft dark shadow on it."
    ),
    "cerca": (
        "Warm light comes only from the light sources drawn in the first image (candles, a lantern, fire, carved "
        "pumpkins, a lamp); everything else is in deep shadow."
    ),
}
FOTO = "Real photograph at night, very low light, sharp focus, crisp real detail, deep blacks."
PEDIDO = (
    "A realistic photograph of the scene drawn in the first image, with the same composition, framing and "
    "camera position. {lugar} {luz} The figure from the second image is exactly where and how it is drawn in "
    "the first image, same size, same pose. {accion} The figure: {personaje} Nobody else is in the image. "
    + FOTO
)
# lo que tapa, fijo desde P1 (la mejor ronda de cada una; P1 sigue abierta)
TAPA = {
    "excursionistas": "tmp/890/p1/excursionistas/delante.png",
    "monte": "tmp/890/p1/monte/delante.png",
    "peter": "tmp/890/p1_r1/peter/delante.png",
    "conejita": None,
}
CASOS = [
    ("excursionistas", "oscuro"),
    ("excursionistas", "atras"),
    ("conejita", "oscuro"),
    ("conejita", "cerca"),
    ("monte", "oscuro"),
    ("peter", "oscuro"),
]


class _Lugar(BaseModel):
    lugar: str


def textos_de(n: str) -> dict:
    if n == "excursionistas":
        return json.loads(Path("tmp/890/prod_thumbnail.json").read_text())["texts"]
    import sqlite3

    sid = {
        "conejita": "15c4ead7-aa0f-4f35-9e1a-31bb007f8524",
        "monte": "7c1518a2-4091-467a-8837-5b645e00000d",
        "peter": "598a3b1d-75ff-4e6b-bae4-4db465468fbf",
    }[n]
    db = sqlite3.connect("file:data/dev/stories.db?mode=ro", uri=True)
    d = json.loads(db.execute("select data from thumbnail where story_id=?", (sid,)).fetchone()[0])
    return d["texts"] | {"_tanda": d["batches"][-1]}


async def main() -> None:
    llm = LLMFactory.get_provider()
    c = ComfyClient(timeout=3600)
    hs = historias()
    lugares: dict = {}
    filas: list = []
    for n, luz in CASOS:
        base, i = hs[n]
        t = textos_de(n)
        D = OUT / f"{n}_{luz}"
        D.mkdir(parents=True, exist_ok=True)
        if n not in lugares:
            r, _ = await generate_structured(
                llm,
                role="consultor",
                prompt=(AQUI / "prompts/lugar.md").read_text().format(lugar=i["place_description"]),
                system_prompt="",
                output=_Lugar,
                images=[boceto_para_la_ia(base / "bocetos/escenario.png")],
            )
            lugares[n] = r.lugar
        fig_b, esc_b = (
            Image.open(base / "bocetos/personaje.png"),
            Image.open(base / "bocetos/escenario.png"),
        )
        sil = silueta_general(fig_b, TAM)
        visible = (
            ImageChops.subtract(sil, Image.open(TAPA[n]).convert("L").resize(TAM))
            if TAPA[n]
            else sil
        )
        sb_p = D / "storyboard.png"
        Image.composite(
            fig_b.convert("RGB").resize(TAM), esc_b.convert("RGB").resize(TAM), visible
        ).save(sb_p)
        fig = D / "figura.png"
        im_.sobre_gris(Image.open(base / "piezas/personaje.png").convert("RGBA")).save(fig)
        pedido = PEDIDO.format(
            lugar=lugares[n], luz=LUCES[luz], accion=t["accion"], personaje=t["personaje"]
        )
        (D / "pedido.txt").write_text(pedido)
        tanda = t.get("_tanda") or {"color": "desaturado", "tone": "gris_azul"}
        for s in (11, 23):
            t0 = time.monotonic()
            p = await c.correr_video(
                "klein_ref",
                {"prompt": pedido, "semilla": s, "lora": 0.0},
                {"storyboard": sb_p, "criatura": fig},
                D / f"klein_s{s}.png",
                WF,
            )
            jpg = D / f"klein_s{s}.jpg"
            im_.colorear(
                Image.open(p).convert("RGB").resize(TAM),
                visible,
                tanda["color"],
                tanda["tone"] or "gris_azul",
                A,
            ).save(jpg, quality=92)
            fila = {
                "caso": f"{n}_{luz}",
                "semilla": s,
                "seg": round(time.monotonic() - t0),
                "nitidez": round(nitidez(jpg)),
                "brillo": round(ImageStat.Stat(ImageOps.grayscale(Image.open(jpg))).mean[0]),
            }
            print(fila, flush=True)
            filas.append(fila)
    await c.liberar()
    (OUT / "lugares.json").write_text(json.dumps(lugares, indent=1, ensure_ascii=False))
    (OUT / "medidas.json").write_text(json.dumps(filas, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
