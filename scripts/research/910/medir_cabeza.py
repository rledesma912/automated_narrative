"""Spec-910: qué tan brusca es la cabeza. blender -b <.blend> --python medir_cabeza.py

Velocidad: grados por cuadro. Tirón: cuánto cambia la velocidad de un cuadro al otro (lo que se ve como un glitch).
"""
import math

import bpy

s, c = bpy.context.scene, bpy.data.objects["cabeza"]
R = []
for f in range(1, s.frame_end + 1):
    s.frame_set(f)
    R.append([math.degrees(a) for a in c.rotation_euler])
for i, n in enumerate(("asiente", "ladea", "gira")):
    v = [r[i] for r in R]
    d = [b - a for a, b in zip(v, v[1:])]
    j = [abs(b - a) for a, b in zip(d, d[1:])]
    print(f"CABEZA {n}: de {min(v):.1f} a {max(v):.1f} · velocidad {max(map(abs, d)):.2f} · tirón {max(j):.2f}")
