"""Spec-840 S9: la tanda 8 con D17 y el buscador de ojos corregido, desde sus fotos (sin GPU).

No escribe en la tanda: deja los JPG en salidas/s9.
"""

import json
import sqlite3
from pathlib import Path

from PIL import Image

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arte import arte
from src.application.services.miniatura.textos import retoques
from src.domain.thumbnail import Thumbnail

SID = "7c1518a2-4091-467a-8837-5b645e00000d"
T8 = Path("data/dev/miniaturas") / SID / "tanda_8"
S = Path(__file__).parent / "salidas" / "s9"
S.mkdir(parents=True, exist_ok=True)
a = arte()
db = sqlite3.connect("data/dev/stories.db")
t = Thumbnail(
    **json.loads(db.execute("select data from thumbnail where story_id=?", (SID,)).fetchone()[0])
)
rojos, limpiar = retoques(t.input, a)
for k, c in a.composiciones.items():
    control = Image.open(T8 / f"{k}_control.png").convert("RGB")
    comp = Image.open(T8 / f"{k}_comp.png").convert("RGB")
    foto = Image.open(T8 / f"{k}_foto.png").convert("RGB")
    fig = Image.open(T8 / f"{k}_figura.png").convert("L").resize(control.size)
    cruda = T8 / f"{k}_criatura_m.png"
    usada = fig
    if cruda.exists():
        pieza = im_.lienzo_rgba(
            im_.con_alfa(Image.open(T8 / f"{k}_criatura_cruda.png"), Image.open(cruda)), a
        )
        usada = im_.figura_o_composicion(fig, pieza.getchannel("A"), a)
    f = im_.mate(im_.despegar(control, usada, a), usada, a)
    if c.modo == "respeta":
        f = im_.devolver_ojos(f, comp, usada, a, a.retoque.ojos_rojos.color if rojos else None)
    f = im_.sin_calidos_afuera(f, usada)
    o = im_.ojos_rojos(foto.resize(f.size), comp.resize(f.size), usada, a)
    out = im_.colorear_en_su_lugar(
        f, usada, foto, comp, t.input.color, "gris_azul", rojos, limpiar, a
    )
    out.save(S / f"{k}.jpg", quality=92)
    print(k, "recorte corregido" if usada is not fig else "recorte bien", o)
hoja = Image.new("RGB", (1280, 1440))
for n, k in enumerate(a.composiciones):
    for i, p in enumerate([S / f"{k}.jpg", S.parent / "tanda7_respaldo" / f"{k}.jpg"]):
        hoja.paste(Image.open(p).convert("RGB").resize((640, 360)), (i * 640, n * 360))
hoja.save(S / "hoja.jpg", quality=92)
