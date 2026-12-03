"""Spec-840 S8: ¿encuentra los dos ojos? Todas las tandas con la casilla y sus fotos. Solo lee."""

import json
import sqlite3
from pathlib import Path

from PIL import Image

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arnes import _colorear
from src.application.services.miniatura.arte import arte
from src.domain.thumbnail import Thumbnail

SID = "7c1518a2-4091-467a-8837-5b645e00000d"
D = Path("data/dev/miniaturas") / SID
a = arte()
fila = sqlite3.connect("data/dev/stories.db").execute(
    "select data from thumbnail where story_id=?", (SID,)
)
t = Thumbnail(**json.loads(fila.fetchone()[0]))
T = (1280, 720)
casos = [(D / f"tanda_{n}", k) for n in (8, 7, 6, 5) for k in a.composiciones]
casos += [
    (Path(f"scripts/research/840/salidas/s3/{x}/tanda_1"), k) for x in "ab" for k in a.composiciones
]
hoja = Image.new("RGB", (1600, 1200))
n = 0
for tanda, k in casos:
    if not (tanda / f"{k}_foto.png").exists():
        continue
    L = lambda s, m="RGB": Image.open(tanda / f"{k}{s}").convert(m).resize(T)  # noqa: B023, E731
    foto = L("_foto.png")
    o = im_.ojos_rojos(foto, L("_comp.png"), L("_alfa.png", "L"), a)
    print(tanda.parent.name, tanda.name, k, [tuple(map(round, p)) for p in o])
    x, y = o[0] if o else (370, 200)
    caja = (int(x) - 100, int(y) - 75, int(x) + 100, int(y) + 75)
    nueva = _colorear(tanda, k, t.input, "gris_azul", a)
    for i, im in enumerate([foto, nueva]):
        hoja.paste(im.crop(caja).resize((200, 150)), (n % 4 * 400 + i * 200, n // 4 * 150))
    n += 1
hoja.save("scripts/research/840/salidas/s8_hoja.jpg", quality=92)
