"""Spec-840 S7: lo de la app sobre lo guardado da lo aprobado (S5, S6) y no toca otras historias.

Solo lee: las tandas no se escriben. Uso: PYTHONPATH=. uv run python scripts/research/840/s7_en_la_app.py
"""

import json
import sqlite3
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arnes import _colorear
from src.application.services.miniatura.arte import arte
from src.domain.thumbnail import Thumbnail

S = Path(__file__).parent / "salidas"
a = arte()
for sid, data in sqlite3.connect("data/dev/stories.db").execute(
    "select story_id, data from thumbnail"
):
    t = Thumbnail(**json.loads(data))
    if not t.last_batch:
        continue
    tanda = Path(f"data/dev/miniaturas/{sid}/tanda_{t.last_batch.n}")
    tono = a.tono_valido(t.input.tone, t.input.place_description)
    for img in t.last_batch.images:
        k = img.template
        sin = Image.open(tanda / f"{k}_sin_color.png").convert("RGB")
        alfa = Image.open(tanda / f"{k}_alfa.png").convert("L")
        siempre = im_.colorear(sin, alfa, t.input.color, tono, a)
        nueva = _colorear(tanda, k, t.input, tono, a)
        d = ImageChops.difference(nueva, siempre).convert("L").point(lambda v: 255 if v > 4 else 0)
        linea = f"{sid[:8]} {k}: pixeles que cambian {d.histogram()[255]}"
        ref = S / ("s6" if k == "fiel_foto" else "s5") / f"{k}.jpg"
        if sid.startswith("7c15"):
            dif = ImageChops.difference(nueva, Image.open(ref).convert("RGB")).convert("L")
            linea += f" | contra la aprobada: media {ImageStat.Stat(dif).mean[0]:.2f}, máx {dif.getextrema()[1]}"
            (S / "s7").mkdir(exist_ok=True)
            nueva.save(S / "s7" / f"{k}.jpg", quality=95)
        print(linea)
