# ruff: noqa: N803, N806  (spike: C y D son la carpeta de salida)
"""Spec-890 §10: la prueba de generalidad. El camino de la ronda 6, igual para las tres historias de Yael
en dev, sin ajustes por historia:
  la IA (GPT, solo texto) escribe desde dónde se ve el lugar y elige lo que tapa según «Qué está haciendo»
  → Python junta sus dos bocetos y saca lo tapado → Klein (sus bocetos + la figura ya hecha) → color.
"""

import asyncio
import json
import sqlite3
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageOps, ImageStat
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent))
from h_storyboard import WF, nitidez  # noqa: E402
from que_tapa import mascara, que_tapa  # noqa: E402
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
ROL = "consultor"
OUT = Path("tmp/890/tres")
HISTORIAS = {
    "conejita": "15c4ead7-aa0f-4f35-9e1a-31bb007f8524",
    "monte": "7c1518a2-4091-467a-8837-5b645e00000d",
    "peter": "598a3b1d-75ff-4e6b-bae4-4db465468fbf",
}
FOTO = "Real photograph at night, very low light, sharp focus, crisp real detail, deep blacks."
PEDIDO = (
    "A realistic photograph of the scene drawn in the first image, with the same composition, framing "
    "and camera position. {lugar} The figure from the second image is exactly where and how it is drawn "
    "in the first image, same size, same pose. {accion} The figure: {personaje} Nobody else is in the "
    "image. " + FOTO
)


class _Lugar(BaseModel):
    lugar: str


async def una(llm, c, nombre: str, sid: str, filas: list) -> None:
    D = OUT / nombre
    D.mkdir(parents=True, exist_ok=True)
    base = Path("data/dev/miniaturas") / sid
    db = sqlite3.connect("file:data/dev/stories.db?mode=ro", uri=True)
    d = json.loads(db.execute("select data from thumbnail where story_id=?", (sid,)).fetchone()[0])
    i, t, tanda = d["input"], d["texts"], d["batches"][-1]
    fig_b, esc_b = (
        Image.open(base / "bocetos/personaje.png"),
        Image.open(base / "bocetos/escenario.png"),
    )
    sil = silueta_general(fig_b, TAM)
    sil.save(D / "silueta.png")
    entero = Image.composite(
        fig_b.convert("RGB").resize(TAM), esc_b.convert("RGB").resize(TAM), sil
    )
    entero_p = D / "storyboard_entero.png"
    entero.save(entero_p)
    # la IA: desde dónde se ve y qué tapa (dos llamadas separadas: juntas no eran estables, ronda 4)
    r, _ = await generate_structured(
        llm,
        role=ROL,
        prompt=(AQUI / "prompts/lugar.md").read_text().format(lugar=i["place_description"]),
        system_prompt="",
        output=_Lugar,
        images=[boceto_para_la_ia(base / "bocetos/escenario.png")],
    )
    accion_es = i["figure_action"] or t.get("relacion", "")
    et, zs, _ = await que_tapa(
        llm, esc_b, sil, entero_p, i["place_description"], accion_es, D, rol=ROL
    )
    delante = mascara(et, [z.numero for z in zs if z.delante], TAM)
    visible = ImageChops.subtract(sil, delante)
    sb = Image.composite(
        fig_b.convert("RGB").resize(TAM), esc_b.convert("RGB").resize(TAM), visible
    )
    sb_p = D / "storyboard.png"
    sb.save(sb_p)
    fig = D / "figura.png"
    im_.sobre_gris(Image.open(base / "piezas/personaje.png").convert("RGBA")).save(fig)
    pedido = PEDIDO.format(lugar=r.lugar, accion=t["accion"], personaje=t["personaje"])
    (D / "ia.json").write_text(
        json.dumps(
            {"lugar": r.lugar, "zonas": [z.model_dump() for z in zs], "pedido": pedido},
            indent=1,
            ensure_ascii=False,
        )
    )
    print(nombre, r.lugar, [(z.numero, z.que_es, z.delante) for z in zs], flush=True)
    for s in (11, 23):
        t0 = time.monotonic()
        p = await c.correr_video(
            "klein_ref",
            {"prompt": pedido, "semilla": s, "lora": 0.0},
            {"storyboard": sb_p, "criatura": fig},
            D / f"klein_s{s}.png",
            WF,
        )
        im = Image.open(p).convert("RGB").resize(TAM)
        jpg = D / f"klein_s{s}.jpg"
        im_.colorear(im, visible, tanda["color"], tanda["tone"], A).save(jpg, quality=92)
        fila = {
            "historia": nombre,
            "semilla": s,
            "seg": round(time.monotonic() - t0),
            "nitidez": round(nitidez(jpg)),
            "brillo": round(ImageStat.Stat(ImageOps.grayscale(Image.open(jpg))).mean[0]),
        }
        print(fila, flush=True)
        filas.append(fila)


async def main() -> None:
    llm = LLMFactory.get_provider()
    c = ComfyClient(timeout=3600)
    filas: list = []
    for nombre, sid in HISTORIAS.items():
        if sys.argv[1:] and nombre not in sys.argv[1:]:
            continue
        await una(llm, c, nombre, sid, filas)
    await c.liberar()
    (OUT / "medidas.json").write_text(json.dumps(filas, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
