"""Spec-840: carga imágenes de un spike como tanda nueva de «El monte prohibido» en dev.

La vista solo conoce las claves de las plantillas: cada imagen del spike entra con una clave
de plantilla (el lugar en la grilla) y el nombre real va en la nota y en el tablero.
Respalda el registro antes de tocarlo.

Uso: uv run python scripts/research/840/cargar_tanda.py <carpeta> <n> "<nota>" \
        A_der=<archivo.jpg> A_izq=<archivo.jpg> C_primer_plano=<archivo.jpg> B_lugar=<archivo.jpg>
"""

import datetime
import json
import shutil
import sqlite3
import sys
from pathlib import Path

ID = "7c1518a2-4091-467a-8837-5b645e00000d"
origen, n, nota = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
mapa = dict(a.split("=", 1) for a in sys.argv[4:])
destino = Path(f"data/dev/miniaturas/{ID}/tanda_{n}")
destino.mkdir(parents=True, exist_ok=True)
for plantilla, archivo in mapa.items():
    shutil.copy(origen / archivo, destino / f"{plantilla}.jpg")
c = sqlite3.connect("data/dev/stories.db")
raw = c.execute("select data from thumbnail where story_id=?", (ID,)).fetchone()[0]
(origen / f"respaldo_antes_tanda_{n}.json").write_text(raw)
d = json.loads(raw)
d["batches"] = [b for b in d["batches"] if b["n"] != n] + [
    {
        "n": n,
        "seed": 840,
        "color": d["input"]["color"],
        "tone": d["input"]["tone"] or "gris_azul",
        "seconds": 0.0,
        "images": [{"template": p, "file": f"tanda_{n}/{p}.jpg", "fused": True} for p in mapa],
        "created_at": datetime.datetime.now().astimezone().isoformat(),
        "nota": nota,
    }
]
c.execute("update thumbnail set data=? where story_id=?", (json.dumps(d, ensure_ascii=False), ID))
c.commit()
print("tanda", n, "cargada:", ", ".join(f"{p} ← {a}" for p, a in mapa.items()))
