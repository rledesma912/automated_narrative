"""Spec-910 P1: calca de la pose los agujeros de la cara (ojos, nariz, boca) para tallarlos en 3D.

uv run --no-project --with opencv-python-headless,numpy python scripts/research/910/calcar.py
"""
import json
from pathlib import Path

import cv2
import numpy as np

RAIZ = Path(__file__).resolve().parents[3]
im = cv2.imread(str(RAIZ / "data/banco/calabaza/poses/quieto_cerca.png"))
E = 5
g = cv2.resize(im, None, fx=E, fy=E, interpolation=cv2.INTER_CUBIC)
hsv = cv2.cvtColor(g, cv2.COLOR_BGR2HSV)
naranja = ((hsv[..., 0] < 22) & (hsv[..., 1] > 90) & (hsv[..., 2] > 58)).astype(np.uint8)
hueco = cv2.morphologyEx(1 - naranja, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))

# Zonas (px de la pose) donde vive cada agujero; el micrófono tapa la punta izquierda de la boca.
ZONAS = {
    "ojo_izq": [(330, 126), (345, 124), (398, 150), (396, 162), (372, 178), (350, 178), (334, 160)],
    "ojo_der": [(429, 146), (476, 94), (490, 96), (494, 130), (478, 154), (450, 156)],
    "nariz": [(400, 194), (410, 160), (415, 160), (436, 184), (430, 192)],
    "boca": [(383, 198), (397, 201), (430, 205), (440, 190), (460, 178), (480, 160), (503, 134),
             (508, 137), (505, 172), (480, 216), (450, 234), (400, 238), (386, 226)],
}  # fmt: skip
salida = {}
for nombre, zona in ZONAS.items():
    m = np.zeros_like(hueco)
    cv2.fillPoly(m, [np.array(zona) * E], 1)
    m = m & hueco
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    # Rellena los huecos y saca las astillas: un contorno que se cruza rompe el tallado.
    m[:] = 0
    cv2.drawContours(m, [max(cs, key=cv2.contourArea)], -1, 1, -1)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    c = cv2.approxPolyDP(c, 2.0, True)[:, 0] / E
    salida[nombre] = c.round(2).tolist()
    cv2.polylines(g, [(c * E).astype(np.int32)], True, (0, 255, 0), 3)
(Path(__file__).parent / "cara.json").write_text(json.dumps(salida))
cv2.imwrite(str(RAIZ / "tmp/910/calco.png"), g[100:1500, 1450:2800])
print({k: len(v) for k, v in salida.items()})
