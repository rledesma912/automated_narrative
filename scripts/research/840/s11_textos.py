"""Spec-840 S11: los textos de punta a punta con D18, tres veces, sin imágenes. No guarda nada."""

import asyncio
import json
import sqlite3
from pathlib import Path

from src.application.services.miniatura.arnes import Arnes
from src.domain.thumbnail import Thumbnail
from src.infrastructure.factories import LLMFactory

SID = "7c1518a2-4091-467a-8837-5b645e00000d"


async def main() -> None:
    fila = sqlite3.connect("data/dev/stories.db").execute(
        "select data from thumbnail where story_id=?", (SID,)
    )
    data = json.loads(fila.fetchone()[0])
    for n in range(3):
        t = Thumbnail(**{**data, "texts": None})
        a = Arnes(None, Path("data/dev/miniaturas") / SID, llm=LLMFactory.get_provider())
        txt = await a.textos(t)
        print("##", n, "\n" + txt.medido, "\nESC:", txt.escenario)
        for k, v in (await a.fotos(t, txt)).items():
            print("  ", k, "->", [f.strip() for f in v.replace(";", ".").split(".") if any(
                w in f.lower() for w in ("bed ", "bed,", "pillow", "painting"))])  # fmt: skip


asyncio.run(main())
