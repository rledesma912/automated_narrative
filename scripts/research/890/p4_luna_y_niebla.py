"""Spec-890 §13.2: repite la última tanda de dev de las cuatro historias (mismos bocetos, figura y
semilla) cambiando una sola cosa del pedido.

  luna    la luz «Casi a oscuras» en positivo, sin nombrar la luna (las 16)
  niebla  la opción 1 con un poco de niebla baja (4)

Uso: set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 PYTHONPATH=. uv run python <este> luna
"""

import asyncio
import json
import sqlite3
import sys
from pathlib import Path

from PIL import Image

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arte import arte
from src.application.services.miniatura.textos import pedido_de_foto
from src.domain.thumbnail import Thumbnail
from src.infrastructure.adapters.comfy.client import ComfyClient

HISTORIAS = {
    "excursionistas": "e53cb072-0fee-4793-9932-ef9d8108257b",
    "conejita": "15c4ead7-aa0f-4f35-9e1a-31bb007f8524",
    "monte": "7c1518a2-4091-467a-8837-5b645e00000d",
    "peter": "598a3b1d-75ff-4e6b-bae4-4db465468fbf",
}
A = arte()
OSCURO = (
    "Dim, even, cold ambient light of a deep night softly lights the scene, enough to see what is "
    "outside and in the background; the sky is a plain dark blue and every lamp is switched off."
)
# ronda 2: «dim, even, ambient» aplanaba (−15 % de nitidez); la frase de siempre sin la negación
OSCURO_2 = (
    "A faint cold glow from the night sky softly lights the scene, enough to see what is outside "
    "and in the background."
)
NIEBLA = (
    "Outdoors, far behind the figure, a little thin mist lies low over the ground; the figure and "
    "everything near it stay crisp and clear."
)

LUCES = {"luna": OSCURO, "luna2": OSCURO_2, "niebla": f"{A.luces['oscuro'].pedido} {NIEBLA}"}


async def main(ronda: str) -> None:
    db = sqlite3.connect("file:data/dev/stories.db?mode=ro", uri=True)
    c = ComfyClient(timeout=3600)
    for nombre, sid in HISTORIAS.items():
        fila = db.execute("SELECT data FROM thumbnail WHERE story_id=?", (sid,)).fetchone()
        t = Thumbnail.model_validate(json.loads(fila[0]))
        b = t.last_batch
        tanda = Path("data/dev/miniaturas") / sid / f"tanda_{b.n}"
        out = Path("tmp/890/p4") / ronda / nombre
        out.mkdir(parents=True, exist_ok=True)
        pedido = pedido_de_foto(t.texts, LUCES[ronda])
        (out / "pedido.txt").write_text(pedido, encoding="utf-8")
        for k, img in enumerate(b.images[:1] if ronda == "niebla" else b.images, start=1):
            foto = await c.correr(
                "klein_bocetos",
                {"prompt": pedido, "semilla": b.seed + k},
                {
                    "storyboard": tanda / f"{img.template}_bocetos.png",
                    "figura": tanda / "figura.png",
                },
                out / f"{k}.png",
            )
            alfa = Image.open(tanda / f"{img.template}_alfa.png").convert("L")
            im = Image.open(foto).convert("RGB").resize((A.lienzo.ancho, A.lienzo.alto))
            im_.colorear(im, alfa, b.color, b.tone, A).save(out / f"{k}.jpg", quality=92)
            print(ronda, nombre, k, flush=True)
    await c.liberar()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
