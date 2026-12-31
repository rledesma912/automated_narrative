"""Spec-910: la Calabaza en 3D, dirigida por una hojita. Corre dentro de Blender, sin abrirlo.

blender -b --factory-startup --python calabaza3d.py -- <toma.json>   (lo llama storyboard.py)

Unidades: 1 = 100 px de la pose (832 × 448); la cámara ve lo mismo que la imagen.
"""
import json
import math
import sys
import wave
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

T = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
CARA = json.loads((Path(__file__).parent / "cara.json").read_text())
W, H, FPS, CX, CY, DIST = 832, 448, 24, 417, 144, 12.0
CAM = Vector(((W / 2 - CX) / 100, -DIST, (CY - H / 2) / 100))
GESTO0, PLANO = T.get("pose", "quieto_cerca").rsplit("_", 1)
MEDIO = PLANO == "medio"  # la misma figura y la misma cámara, con el encuadre más abierto
bpy.ops.wm.read_factory_settings(use_empty=True)
esc = bpy.context.scene


def p3(px, py, y=0.0):
    """El punto de la pose, visto desde la cámara, a la profundidad y (y=0: el centro de la cabeza)."""
    plano = Vector(((px - CX) / 100, 0, (CY - py) / 100))
    return CAM + (plano - CAM) * ((y + DIST) / DIST)


def material(nombre, color, rugoso=0.6, emite=0.0):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rugoso
    if emite:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emite
    return m


NARANJA = material("cascara", (0.62, 0.15, 0.02), 0.5)
PULPA = material("pulpa", (0.75, 0.28, 0.06), 0.7)
HUECO = material("hueco", (0.004, 0.001, 0.008), 1)
NEGRO = material("negro", (0.012, 0.011, 0.014), 0.45)
TELA = material("tela", (0.018, 0.016, 0.022), 0.9)
VIOLETA = material("violeta", (0.09, 0.015, 0.16), 0.7)
VERDE = material("tallo", (0.10, 0.11, 0.025), 0.8)
OJO = material("ojo", (0.42, 0.07, 0.95), 0.5, 1.6)


def objeto(nombre, bm, *mats, suave=True):
    malla = bpy.data.meshes.new(nombre)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(malla)
    bm.free()
    for m in mats:
        malla.materials.append(m)
    for f in malla.polygons:
        f.use_smooth = suave
    o = bpy.data.objects.new(nombre, malla)
    esc.collection.objects.link(o)
    return o


def prisma(nombre, poli, y0, y1, mat, bisel=0.0):
    """El contorno de la pose hecho volumen, en el cono de la cámara."""
    bm = bmesh.new()
    a = [bm.verts.new(p3(x, y, y0)) for x, y in poli]
    b = [bm.verts.new(p3(x, y, y1)) for x, y in poli]
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    for i in range(len(poli)):
        j = (i + 1) % len(poli)
        bm.faces.new((a[j], a[i], b[i], b[j]))
    bm.normal_update()  # sin esto las tapas de un contorno con dientes se cierran mal
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    o = objeto(nombre, bm, mat, suave=bool(bisel))
    if bisel:
        m = o.modifiers.new("bisel", "BEVEL")
        m.width, m.segments, m.limit_method = bisel, 4, "ANGLE"
    return o


def cascaron(nombre, k, mat):
    """La calabaza: un elipsoide algo cuadrado, con gajos, ladeado como en la pose."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=384, v_segments=192, radius=1)
    for v in bm.verts:
        x, y, z = v.co
        an, r = math.atan2(y, x), math.hypot(x, y)
        gajo = 1 - 0.055 * (1 - abs(math.sin(an * 7))) ** 2.2 * min(1, r * 1.6)
        r2 = r ** 0.82 * gajo
        hundido = 0.13 * math.exp(-((r / 0.33) ** 2)) * (1 if z > 0 else 0.6)
        z2 = math.copysign(abs(z) ** 0.92, z) * (1.1 - hundido)
        v.co = (math.cos(an) * r2 * 1.035 * k, math.sin(an) * r2 * k, z2 * k)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(-math.radians(9), 3, "Y"))
    return objeto(nombre, bm, mat)


def booleano(o, otro, op):
    m = o.modifiers.new("b", "BOOLEAN")
    m.object, m.operation, m.solver = otro, op, "MANIFOLD"
    with bpy.context.temp_override(object=o, active_object=o):
        bpy.ops.object.modifier_apply(modifier=m.name)


def vacio(nombre, en=(0, 0, 0), padre=None):
    o = bpy.data.objects.new(nombre, None)
    o.location = en
    o.rotation_mode = "XYZ"
    esc.collection.objects.link(o)
    if padre:
        o.parent = padre
        o.matrix_parent_inverse = Matrix.Translation(-padre_mundo(padre))
    return o


def padre_mundo(p):
    v = Vector(p.location)
    while p.parent:
        p = p.parent
        v = v if p.parent is None else v
    return v


def colgar(o, padre):
    o.parent = padre
    o.matrix_parent_inverse = Matrix.Translation(-Vector(padre["en"]))


def pivote(nombre, en, padre=None):
    o = vacio(nombre, en)
    o["en"] = list(en)
    if padre:
        colgar(o, padre)
    return o


def capsula(nombre, a, b, r, mat, r2=None):
    bm = bmesh.new()
    a, b = Vector(a), Vector(b)
    eje = b - a
    bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=r, radius2=r2 or r, depth=eje.length)
    giro = eje.to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=Matrix.Translation((a + b) / 2) @ giro, verts=bm.verts)
    for p, rr in ((a, r), (b, r2 or r)):
        e = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=rr)
        bmesh.ops.translate(bm, verts=e["verts"], vec=p)
    return objeto(nombre, bm, mat)


# ── El personaje ─────────────────────────────────────────────────────────────
CUERPO = pivote("cuerpo", (0, 0.3, -3.2))
CABEZA = pivote("cabeza", (0, 0.25, -0.95), CUERPO)  # gira sobre el cuello
MANO = pivote("mano", tuple(p3(250, 420, -1.4)), CUERPO)

cabeza = cascaron("calabaza", 1.0, NARANJA)
booleano(cabeza, cascaron("adentro", 0.86, HUECO), "DIFFERENCE")
for nombre in ("ojo_izq", "ojo_der", "nariz", "boca"):
    booleano(cabeza, prisma(nombre, CARA[nombre], -2.0, -0.15, HUECO if nombre == "boca" else PULPA), "DIFFERENCE")

# La punta de la sonrisa que en la pose tapa el micrófono, para cuando la cabeza gira.
PUNTA = [(388, 201), (374, 199), (348, 187), (353, 196), (371, 211), (388, 224)]
booleano(cabeza, prisma("punta", PUNTA, -2.0, -0.15, HUECO), "DIFFERENCE")
for n in ("adentro", "ojo_izq", "ojo_der", "nariz", "boca", "punta"):
    bpy.data.objects.remove(bpy.data.objects[n])
colgar(cabeza, CABEZA)

# La boca: la cabeza queda entera. Los dientes de abajo bajan y los de arriba suben apenas; la
# cáscara de alrededor acompaña cada vez menos, y el mentón, la nariz y las puntas no se mueven.
LINEA = [(x / 5 + 290, y / 5 + 20) for x, y in [
    (290, 835), (330, 880), (400, 940), (470, 975), (540, 1008), (590, 1006), (675, 1010), (735, 968),
    (800, 950), (870, 907), (940, 850), (1020, 738), (1072, 598)]]  # fmt: skip
LX, LY = zip(*LINEA)
BAJA, SUBE = 14.0, 6.0  # px, con la boca abierta del todo
LUZ = 2.2  # px que quedan entre los dientes con la boca cerrada: una línea, no un borrón


def bordes(x):
    """El borde de arriba y el de abajo de la boca en la columna x (None si ahí no hay boca)."""
    ys = []
    for poli in (CARA["boca"], PUNTA):
        for (x0, y0), (x1, y1) in zip(poli, poli[1:] + poli[:1]):
            if (x0 <= x < x1) or (x1 <= x < x0):
                ys.append(y0 + (y1 - y0) * (x - x0) / (x1 - x0))
    return (min(ys), max(ys)) if ys else None


BX = [x for x in np.arange(346, 507, 0.25) if bordes(x)]
ARRIBA, ABAJO = (np.array(v) for v in zip(*(bordes(x) for x in BX)))
FALTA = np.maximum(0, ABAJO - ARRIBA - LUZ)
_k = np.hanning(241) / np.hanning(241).sum()  # lejos del borde la cáscara no copia los dientes
FALTA_LISA = np.convolve(np.pad(FALTA, 120, "edge"), _k, "valid")


def mezcla(v, a, b):
    u = min(1, max(0, (v - a) / (b - a)))
    return u * u * (3 - 2 * u)


cabeza.shape_key_add(name="Basis")
abre_k = cabeza.shape_key_add(name="abre")
cierra_k = cabeza.shape_key_add(name="cierra")
for v, k, kc in zip(cabeza.data.vertices, abre_k.data, cierra_k.data):
    p = v.co
    if p.y > 0.05:
        continue
    esc_y = DIST / (p.y + DIST)
    px = CX + (CAM.x + (p.x - CAM.x) * esc_y) * 100
    py = CY - (CAM.z + (p.z - CAM.z) * esc_y) * 100
    if not LX[0] < px < LX[-1]:
        continue
    d = py - float(np.interp(px, LX, LY))
    ancho = math.sin(math.pi * (px - LX[0]) / (LX[-1] - LX[0])) ** 0.7
    corre = -BAJA * (1 - mezcla(d, 12, 52)) if d > 0 else SUBE * (1 - mezcla(-d, 12, 30))
    z = p.z + corre * ancho / 100
    # Resbala sobre la calabaza sin despegarse, y sin perder recorrido en la curva.
    k.co = (p.x, -math.sqrt(max(0.02, p.length_squared - p.x**2 - z**2)), z)
    # Cerrar: cada diente va a buscar su hueco. Los de abajo hacen casi todo (arriba está la nariz).
    if BX[0] < px < BX[-1]:
        arr, aba = float(np.interp(px, BX, ARRIBA)), float(np.interp(px, BX, ABAJO))
        medio = arr + 0.3 * (aba - arr)
        lejos = py - aba if py > medio else arr - py
        u = mezcla(lejos, 0, 9)
        falta = float(np.interp(px, BX, FALTA)) * (1 - u) + float(np.interp(px, BX, FALTA_LISA)) * u
        corre = 0.7 * falta * (1 - mezcla(lejos, 1, 23)) if py > medio else -0.3 * falta * (1 - mezcla(lejos, 0, 12))
        z = p.z + corre / 100
        # Sigue la curva hacia adentro o hacia afuera, sin perder recorrido.
        kc.co = (p.x, -math.sqrt(max(0.02, p.length_squared - p.x**2 - z**2)), z)


# Fondo oscuro de la boca y de los ojos: adentro no se ve la luz de atrás.
bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=0.8)
bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0.35, 0.05))
colgar(objeto("fondo_cara", bm, HUECO), CABEZA)

OJOS = []
for px, py in ((372.5, 152), (457.5, 130)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=0.052)
    en = p3(px, py, -0.66)
    bmesh.ops.translate(bm, verts=bm.verts, vec=en)
    piv = pivote(f"mirada{px}", (0, 0, 0), CABEZA)
    colgar(objeto("ojo", bm, OJO), piv)
    OJOS.append(piv)

colgar(capsula("tallo", p3(404, 46, 0), p3(385, -4, 0.05), 0.24, VERDE, 0.12), CABEZA)
for px, py, y, an in ((534, 121, 0.0, 14), (309, 158, 0.1, -10)):  # auriculares
    for r, largo, mat, corre in ((0.54, 0.26, NEGRO, 0), (0.44, 0.40, VIOLETA, 0.02)):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=64, radius1=r, radius2=r * 0.93, depth=largo)
        lado = 1 if px > CX else -1
        giro = Matrix.Rotation(math.radians(90 * lado), 4, "Y") @ Matrix.Rotation(math.radians(an), 4, "X")
        bmesh.ops.transform(bm, matrix=Matrix.Translation(p3(px, py, y) + Vector((corre * lado, 0, 0))) @ giro, verts=bm.verts)
        o = objeto("auricular", bm, mat)
        b = o.modifiers.new("bisel", "BEVEL")
        b.width, b.segments = 0.06, 4
        colgar(o, CABEZA)
arco = [(305, 118), (302, 85), (318, 45), (350, 14), (395, -4), (445, -4), (490, 14), (520, 46), (533, 80)]
for a, b in zip(arco, arco[1:]):
    colgar(capsula("arco", p3(*a, 0.05), p3(*b, 0.05), 0.07, NEGRO), CABEZA)

# El cuerpo, simple y calcado de la pose
CAPA = [(130, 470), (180, 390), (228, 288), (262, 268), (330, 238), (417, 228), (505, 224), (600, 252), (642, 285), (668, 350), (705, 470)]
PIEZAS = [
    ("torso", CAPA, 0.1, 1.3, TELA, 0.25),
    ("cuello_capa", [(256, 246), (320, 232), (345, 226), (500, 214), (548, 194), (622, 242), (560, 262), (505, 270), (417, 262), (300, 262)], 0.35, 0.9, NEGRO, 0.06),
    ("vivo_der", [(622, 242), (560, 256), (500, 268), (505, 275), (565, 264), (624, 247)], 0.2, 0.45, VIOLETA, 0.02),
    ("camisa", [(368, 258), (398, 280), (417, 285), (440, 278), (497, 228), (502, 266), (400, 388), (372, 330)], -0.2, 0.3, VIOLETA, 0.05),
    ("saco_izq", [(300, 262), (366, 262), (372, 335), (398, 390), (380, 470), (290, 470)], -0.15, 0.3, TELA, 0.05),
    ("saco_der", [(503, 266), (520, 300), (560, 470), (396, 470), (402, 390)], -0.15, 0.3, TELA, 0.05),
    ("capa_der", [(505, 268), (600, 256), (660, 340), (695, 470), (572, 470)], -0.3, 0.2, NEGRO, 0.12),
]  # fmt: skip
if MEDIO:  # el cuerpo sigue hasta la cintura y la capa cae a los costados
    LARGO = {(130, 470): [(135, 690), (137, 485), (163, 428)], (180, 390): [], (705, 470): [(722, 469), (757, 690)]}
    PIEZAS = [(n, [q for v in poli for q in LARGO.get(v, [(v[0], 690) if v[1] == 470 else v])], *resto) for n, poli, *resto in PIEZAS]
if GESTO0 == "bienvenida":  # la capa echada sobre el hombro: el brazo queda libre
    PIEZAS[-1] = ("capa_der", [(494, 270), (636, 274), (661, 316), (640, 393), (533, 325)], -0.15, 0.25, NEGRO, 0.08)
for n, poli, y0, y1, mat, bis in PIEZAS:
    colgar(prisma(n, poli, y0, y1, mat, bis), CUERPO)
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=0.45, radius2=0.4, depth=0.9)
bmesh.ops.translate(bm, verts=bm.verts, vec=(0.05, 0.35, -1.3))
colgar(objeto("cuello", bm, HUECO), CUERPO)

# Las manos, calcadas de la pose: cada dedo con sus nudillos, y todo fundido en un guante.
def guante(nombre, tiras, padre):
    """`tiras`: [(puntos (px, py, profundidad), radio en px)]."""
    bm = bmesh.new()
    for puntos, radio in tiras:
        q = [p3(*v) for v in puntos]
        for v in q:
            e = bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=radio / 100)
            bmesh.ops.translate(bm, verts=e["verts"], vec=v)
        for a, b in zip(q, q[1:]):
            e = bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=radio / 100, radius2=radio / 100, depth=(b - a).length)
            giro = (b - a).to_track_quat("Z", "Y").to_matrix().to_4x4()
            bmesh.ops.transform(bm, matrix=Matrix.Translation((a + b) / 2) @ giro, verts=e["verts"])
    o = objeto(nombre, bm, NEGRO)
    m = o.modifiers.new("fundir", "REMESH")
    m.mode, m.voxel_size, m.use_smooth_shade = "VOXEL", 0.018, True
    m = o.modifiers.new("alisar", "SMOOTH")
    m.factor, m.iterations = 0.5, 3
    colgar(o, padre)


def q(x, y, prof):  # del recorte ampliado de la mano (×4) a la pose
    return (170 + x / 4, 178 + y / 4, prof)


M = -1.38  # la profundidad del micrófono
GRIS = material("malla", (0.03, 0.03, 0.032), 0.9)
METAL = material("mango", (0.03, 0.03, 0.034), 0.3)
for n, a, b, ra, rb, mat in (
    ("mic_cabeza", q(782, 160, M), q(745, 225, M), 0.215, 0.215, GRIS),
    ("mic_aro", q(730, 250, M), q(722, 266, M), 0.2, 0.18, METAL),
    ("mic_mango", q(712, 285, M), q(480, 735, M), 0.155, 0.125, METAL),
    ("mic_punta", q(455, 770, M), q(385, 915, M), 0.095, 0.085, METAL),
):
    colgar(capsula(n, p3(*a), p3(*b), ra, mat, rb), MANO)
guante("mano_mic", [
    ([q(440, 400, M - 0.02), q(585, 290, M - 0.2), q(695, 365, M - 0.24)], 10),        # índice
    ([q(400, 440, M - 0.02), q(560, 405, M - 0.24), q(665, 500, M - 0.27), q(668, 550, M - 0.12)], 11),
    ([q(390, 530, M - 0.02), q(525, 510, M - 0.24), q(620, 595, M - 0.27), q(622, 635, M - 0.12)], 10.5),
    ([q(390, 600, M - 0.02), q(485, 595, M - 0.2), q(578, 660, M - 0.22)], 9.5),        # meñique
    ([q(640, 560, M + 0.24), q(730, 490, M + 0.12), q(772, 452, M + 0.02)], 9),         # pulgar, por detrás
    ([q(410, 440, M + 0.08), q(370, 560, M + 0.1), q(360, 640, M + 0.12)], 15),         # dorso
    ([q(480, 470, M + 0.24), q(420, 620, M + 0.24)], 14),                               # palma
    ([q(350, 660, M + 0.14), q(325, 800, M + 0.3)], 16),                                # muñeca
], MANO)
colgar(capsula("punio", p3(*q(345, 800, M + 0.42)), p3(*q(225, 1010, M + 0.7)), 0.3, VIOLETA, 0.36), MANO)
colgar(capsula("manga", p3(*q(270, 960, M + 0.75)), p3(*q(60, 1250, M + 1.1)), 0.4, TELA, 0.5), MANO)
MANO2 = pivote("mano2", tuple(p3(480, 440, -0.8)), CUERPO)

# El brazo libre: un gesto dice dónde van la muñeca y el codo, hacia dónde miran los dedos y el
# pulgar, y cuánto se cierra cada dedo. Calcados de las poses de la biblioteca (quieto, bienvenida, señala).
#   dedos / pulgar_a: direcciones (derecha, fondo, arriba) · cierra: índice → meñique, 0 recto y 1 puño
#   pulgar: cuánto va hacia su costado, hacia los dedos y hacia la palma
GESTOS = {
    "pecho": dict(muneca=(498, 434, -0.66), codo=(650, 570, 0.0), dedos=(-1, -0.05, 0.1), pulgar_a=(0.1, -0.1, 1),
                  cierra=(0.16, 0.18, 0.2, 0.24), separa=0.15, pulgar=(0.75, 0.6, 0.0)),
    "abierta": dict(muneca=(692, 345, -1.0), codo=(668, 540, -0.5), dedos=(0.22, -0.15, 1), pulgar_a=(-0.85, -0.5, 0.1),
                    cierra=(0.1, 0.16, 0.12, 0.08), separa=1.0, pulgar=(0.8, 0.6, 0.25)),
    "afuera": dict(muneca=(716, 364, -0.9), codo=(684, 545, -0.4), dedos=(0.6, -0.4, 0.72), pulgar_a=(-0.55, -0.45, 0.75),
                   cierra=(0.05, 0.1, 0.1, 0.1), separa=0.9, pulgar=(0.85, 0.5, 0.15)),
    "advierte": dict(muneca=(646, 356, -1.0), codo=(664, 545, -0.4), dedos=(-0.05, -0.15, 1), pulgar_a=(-0.9, -0.35, 0.1),
                     cierra=(0.02, 0.92, 0.96, 1.0), separa=0.1, pulgar=(0.35, 0.7, 0.6)),
    "oreja": dict(muneca=(652, 226, -0.55), codo=(708, 420, -0.2), dedos=(-0.75, -0.1, 0.65), pulgar_a=(0.55, 0.33, 0.69),
                  cierra=(0.22, 0.24, 0.26, 0.3), separa=0.4, pulgar=(0.5, 0.75, 0.1)),
    "lejos": dict(muneca=(705, 330, -0.9), codo=(664, 520, -0.4), dedos=(0.85, 0.1, 0.5), pulgar_a=(-0.5, -0.2, 0.85),
                  cierra=(0.02, 0.9, 0.95, 1.0), separa=0.1, pulgar=(0.4, 0.7, 0.6)),
    "frena": dict(muneca=(648, 352, -1.6), codo=(668, 540, -0.4), dedos=(-0.05, -0.25, 1), pulgar_a=(-1, 0, 0),
                  cierra=(0.02, 0.02, 0.03, 0.04), separa=0.45, pulgar=(0.75, 0.65, 0.0)),
    "ven": dict(muneca=(612, 388, -1.5), codo=(668, 540, -0.2), dedos=(-0.1, -0.6, 0.8), pulgar_a=(1, -0.06, 0.08),
                cierra=(0.1, 0.12, 0.16, 0.2), separa=0.4, pulgar=(0.5, 0.8, 0.1)),
    "ven_ya": dict(muneca=(608, 380, -1.4), codo=(668, 540, -0.2), dedos=(-0.1, -0.4, 0.9), pulgar_a=(1, -0.06, 0.08),
                   cierra=(0.55, 0.62, 0.7, 0.78), separa=0.2, pulgar=(0.5, 0.8, 0.1)),
    "puno": dict(muneca=(606, 366, -1.4), codo=(668, 530, -0.2), dedos=(-0.35, -0.6, 0.75), pulgar_a=(-0.6, 0.1, 0.7),
                 cierra=(0.92, 0.95, 0.98, 1.0), separa=0.0, pulgar=(0.25, 0.75, 0.7)),
    "presenta": dict(muneca=(662, 386, -1.1), codo=(660, 550, -0.4), dedos=(0.62, -0.55, 0.5), pulgar_a=(-0.4, -0.35, 0.9),
                     cierra=(0.04, 0.06, 0.07, 0.08), separa=0.8, pulgar=(0.85, 0.5, 0.1)),
    "charla": dict(muneca=(622, 396, -1.4), codo=(668, 545, -0.2), dedos=(-0.35, -0.7, 0.6), pulgar_a=(-0.3, 0.2, 0.9),
                   cierra=(0.12, 0.16, 0.2, 0.24), separa=0.3, pulgar=(0.7, 0.6, 0.0)),
    "charla_b": dict(muneca=(650, 380, -1.4), codo=(668, 545, -0.2), dedos=(0.1, -0.65, 0.7), pulgar_a=(-0.6, 0.1, 0.8),
                     cierra=(0.08, 0.12, 0.16, 0.2), separa=0.5, pulgar=(0.75, 0.6, 0.0)),
    "secreto": dict(muneca=(580, 306, -1.2), codo=(680, 500, -0.3), dedos=(-0.15, -0.1, 1), pulgar_a=(0.5, 0.8, 0),
                    cierra=(0.08, 0.08, 0.08, 0.1), separa=0.05, pulgar=(0.35, 0.8, 0.2)),
    "encoge": dict(muneca=(648, 390, -1.1), codo=(664, 550, -0.3), dedos=(0.45, -0.5, 0.6), pulgar_a=(0.5, 0.6, 0.1),
                   cierra=(0.1, 0.14, 0.18, 0.22), separa=0.7, pulgar=(0.8, 0.5, 0.0)),
    "descarta": dict(muneca=(668, 366, -1.1), codo=(664, 550, -0.4), dedos=(0.72, -0.45, 0.12), pulgar_a=(0.1, 0.1, 1),
                     cierra=(0.06, 0.1, 0.14, 0.18), separa=0.4, pulgar=(0.7, 0.65, 0.0)),
    "chau_a": dict(muneca=(646, 336, -1.2), codo=(668, 540, -0.4), dedos=(-0.28, -0.12, 1), pulgar_a=(-1, 0, -0.28),
                   cierra=(0.04, 0.05, 0.06, 0.08), separa=0.6, pulgar=(0.75, 0.65, 0.0)),
    "chau_b": dict(muneca=(666, 336, -1.2), codo=(668, 540, -0.4), dedos=(0.3, -0.12, 1), pulgar_a=(-1, 0, 0.3),
                   cierra=(0.04, 0.05, 0.06, 0.08), separa=0.6, pulgar=(0.75, 0.65, 0.0)),
    "senala": dict(muneca=(604, 350, -2.0), codo=(668, 520, -0.2), dedos=(-0.14, -1, 0.14), pulgar_a=(-0.45, 0.25, 0.9),
                   cierra=(0.02, 0.9, 0.95, 1.0), separa=0.1, pulgar=(0.55, 0.65, 0.5)),
}  # fmt: skip
# Los mismos gestos pensados con el brazo articulado (brazo.py). La mano sigue la línea del antebrazo.
if T.get("articula"):
    GESTOS |= {
        "abierta": dict(muneca=(772, 372, -0.95), codo=(684, 528, -0.35), dedos=(0.62, -0.45, 0.62), pulgar_a=(-0.6, 0.1, 0.75),
                        cierra=(0.08, 0.14, 0.2, 0.26), separa=0.55, pulgar=(0.75, 0.65, 0.0)),
        "frena": dict(muneca=(668, 336, -1.15), codo=(672, 530, -0.3), dedos=(0.0, 0.05, 1), pulgar_a=(-1, 0.1, 0),
                      cierra=(0.05, 0.03, 0.05, 0.09), separa=0.5, pulgar=(0.7, 0.7, 0.0)),
        "advierte": dict(muneca=(650, 338, -1.0), codo=(676, 530, -0.3), dedos=(-0.1, -0.1, 1), pulgar_a=(-0.8, 0.55, 0),
                         cierra=(0.02, 0.86, 0.92, 0.96), separa=0.1, pulgar=(0.3, 0.75, 0.6)),
        "lejos": dict(muneca=(872, 352, -0.7), codo=(736, 474, -0.1), dedos=(0.8, -0.25, 0.5), pulgar_a=(-0.4, -0.5, 0.75),
                      cierra=(0.02, 0.84, 0.9, 0.95), separa=0.1, pulgar=(0.35, 0.75, 0.55)),
        "oreja": dict(muneca=(678, 196, -0.4), codo=(756, 388, -0.2), dedos=(-0.85, 0.0, 0.45), pulgar_a=(0.1, 0.9, 0.1),
                      cierra=(0.16, 0.18, 0.2, 0.24), separa=0.35, pulgar=(0.6, 0.75, 0.1)),
        "barre_a": dict(muneca=(572, 366, -1.5), codo=(664, 520, -0.5), dedos=(-0.35, -0.3, 0.9), pulgar_a=(-0.9, 0.2, -0.3),
                        cierra=(0.08, 0.06, 0.09, 0.14), separa=0.6, pulgar=(0.75, 0.65, 0.0)),
        "barre_b": dict(muneca=(806, 352, -0.9), codo=(702, 510, -0.3), dedos=(0.55, -0.25, 0.8), pulgar_a=(-0.7, 0.1, 0.5),
                        cierra=(0.05, 0.05, 0.08, 0.12), separa=0.7, pulgar=(0.75, 0.65, 0.0)),
        "menton": dict(muneca=(566, 330, -1.15), codo=(656, 500, -0.6), dedos=(-0.7, -0.1, 0.75), pulgar_a=(0.3, 0.6, 0.6),
                       cierra=(0.22, 0.6, 0.66, 0.72), separa=0.2, pulgar=(0.5, 0.8, 0.3)),
        "atras": dict(muneca=(672, 326, -0.8), codo=(694, 520, -0.3), dedos=(-0.35, -0.1, 0.95), pulgar_a=(0.85, 0.4, 0.3),
                      cierra=(0.9, 0.94, 0.97, 1.0), separa=0.0, pulgar=(1.0, 0.2, 0.0)),
        "calma_a": dict(muneca=(640, 326, -1.5), codo=(676, 520, -0.3), dedos=(-0.6, -0.7, 0.25), pulgar_a=(-0.7, 0.6, 0.0),
                        cierra=(0.06, 0.06, 0.08, 0.1), separa=0.6, pulgar=(0.75, 0.65, 0.0)),
        "calma_b": dict(muneca=(634, 368, -1.6), codo=(676, 540, -0.3), dedos=(-0.6, -0.7, 0.0), pulgar_a=(-0.7, 0.6, 0.0),
                        cierra=(0.03, 0.03, 0.05, 0.07), separa=0.7, pulgar=(0.75, 0.65, 0.0)),
        "encoge": dict(muneca=(738, 404, -1.2), codo=(686, 545, -0.3), dedos=(0.6, -0.6, 0.4), pulgar_a=(0.6, 0.6, 0.0),
                       cierra=(0.1, 0.14, 0.18, 0.22), separa=0.7, pulgar=(0.8, 0.5, 0.0)),
        "poquito": dict(muneca=(660, 336, -1.1), codo=(680, 528, -0.3), dedos=(0.0, -0.1, 1), pulgar_a=(-0.25, 0.95, 0.0),
                        cierra=(0.36, 0.88, 0.94, 0.98), separa=0.1, pulgar=(0.1, 0.75, 0.7)),
        "garra": dict(muneca=(654, 340, -1.4), codo=(674, 530, -0.3), dedos=(-0.1, -0.3, 0.95), pulgar_a=(-1, 0.05, -0.05),
                      cierra=(0.24, 0.26, 0.28, 0.32), separa=1.3, pulgar=(0.9, 0.4, 0.35)),
        "aprieta": dict(muneca=(648, 356, -1.5), codo=(674, 534, -0.3), dedos=(-0.1, -0.3, 0.95), pulgar_a=(-1, 0.05, -0.05),
                        cierra=(0.92, 0.95, 0.98, 1.0), separa=0.0, pulgar=(0.3, 0.75, 0.7)),
        "uno": dict(muneca=(656, 330, -1.0), codo=(680, 528, -0.3), dedos=(-0.05, -0.05, 1), pulgar_a=(-1, 0.1, 0),
                    cierra=(0.02, 0.88, 0.93, 0.97), separa=0.2, pulgar=(0.25, 0.75, 0.7)),
        "dos": dict(muneca=(658, 328, -1.0), codo=(680, 528, -0.3), dedos=(-0.02, -0.05, 1), pulgar_a=(-1, 0.1, 0),
                    cierra=(0.02, 0.02, 0.93, 0.97), separa=0.9, pulgar=(0.25, 0.75, 0.7)),
        "tres": dict(muneca=(660, 326, -1.0), codo=(680, 528, -0.3), dedos=(0.0, -0.05, 1), pulgar_a=(-1, 0.1, 0),
                     cierra=(0.02, 0.02, 0.02, 0.95), separa=0.9, pulgar=(0.25, 0.7, 0.7)),
        "ola_a": dict(muneca=(650, 344, -1.3), codo=(676, 532, -0.3), dedos=(-0.2, -0.2, 0.95), pulgar_a=(-0.8, 0.6, 0.0),
                      cierra=(0.05, 0.05, 0.06, 0.08), separa=0.8, pulgar=(0.8, 0.6, 0.0)),
        "ola_b": dict(muneca=(650, 344, -1.3), codo=(676, 532, -0.3), dedos=(-0.2, -0.2, 0.95), pulgar_a=(-0.8, 0.6, 0.0),
                      cierra=(0.06, 0.25, 0.6, 0.9), separa=0.5, pulgar=(0.75, 0.65, 0.1)),
        "ola_c": dict(muneca=(648, 350, -1.35), codo=(676, 532, -0.3), dedos=(-0.2, -0.2, 0.95), pulgar_a=(-0.8, 0.6, 0.0),
                      cierra=(0.72, 0.85, 0.93, 0.98), separa=0.1, pulgar=(0.4, 0.75, 0.5)),
        "chau_a": dict(muneca=(664, 286, -0.95), codo=(700, 480, -0.35), dedos=(-0.12, 0.0, 1), pulgar_a=(-1, 0.1, -0.1),
                       cierra=(0.07, 0.06, 0.08, 0.12), separa=0.6, pulgar=(0.75, 0.65, 0.0)),
        "chau_b": dict(muneca=(752, 290, -0.95), codo=(704, 480, -0.35), dedos=(0.34, 0.0, 1), pulgar_a=(-1, 0.1, 0.3),
                       cierra=(0.07, 0.06, 0.08, 0.12), separa=0.6, pulgar=(0.75, 0.65, 0.0)),
    }  # fmt: skip
LARGOS = [(0.36, 0.25, 0.2), (0.4, 0.28, 0.21), (0.37, 0.26, 0.2), (0.29, 0.2, 0.17)]


def numeros(g):
    return np.array([*p3(*g["muneca"]), *p3(*g["codo"]), *g["dedos"], *g["pulgar_a"], *g["cierra"], g["separa"], *g["pulgar"]], float)


def bolitas(v):
    """La mano como bolitas (centro, radio): el remesh las funde en un guante."""
    W3, F, U = Vector(v[0:3]), Vector(v[6:9]).normalized(), Vector(v[9:12])
    U = (U - F * U.dot(F)).normalized()
    D = U.cross(F)  # el dorso
    sale = []

    def tira(a, b, ra, rb, n):
        sale.extend((a.lerp(b, i / (n - 1)), ra + (rb - ra) * i / (n - 1)) for i in range(n))

    tira(W3 - F * 0.14, W3 + F * 0.05, 0.17, 0.165, 4)  # la muñeca del guante
    for i, (lado, largos) in enumerate(zip((0.215, 0.075, -0.07, -0.205), LARGOS)):
        nudo = W3 + F * (0.62 - 0.05 * abs(i - 1)) + U * lado
        tira(W3 + F * 0.05 + U * lado * 0.55, nudo, 0.145, 0.118, 6)
        ab = math.radians((1.4 - i) * 11 * v[16])
        base = F * math.cos(ab) + U * math.sin(ab)
        ang, p = 0.0, nudo
        for largo, dobla, ra in zip(largos, (78, 98, 62), (0.108, 0.1, 0.09)):
            ang += math.radians(dobla) * v[12 + i]
            sig = p + (base * math.cos(ang) - D * math.sin(ang)) * largo
            tira(p, sig, ra, ra - 0.01, 6)
            p = sig
    b = W3 + F * 0.16 + U * 0.17
    d1 = (U * v[17] + F * v[18] - D * v[19]).normalized()
    d2 = (d1 + F * 0.45 - D * v[19] * 0.6).normalized()
    tira(b, b + d1 * 0.4, 0.135, 0.108, 6)
    tira(b + d1 * 0.4, b + d1 * 0.4 + d2 * 0.33, 0.106, 0.095, 6)
    return sale


_bm = bmesh.new()
bmesh.ops.create_icosphere(_bm, subdivisions=2, radius=1)
BOLA = np.array([v.co[:] for v in _bm.verts])
CARAS = np.array([[v.index for v in f.verts] for f in _bm.faces])
_bm.free()


def puntos(v):
    return np.concatenate([np.array(c) + BOLA * radio for c, radio in bolitas(v)])


_v0 = puntos(numeros(GESTOS["pecho"]))
_n = len(_v0) // len(BOLA)
_malla = bpy.data.meshes.new("mano_libre")
_malla.from_pydata(_v0.tolist(), [], np.concatenate([CARAS + i * len(BOLA) for i in range(_n)]).tolist())
_malla.materials.append(NEGRO)
LIBRE = bpy.data.objects.new("mano_libre", _malla)
esc.collection.objects.link(LIBRE)
for m in (LIBRE.modifiers.new("fundir", "REMESH"),):
    m.mode, m.voxel_size, m.use_smooth_shade = "VOXEL", 0.02, True
m = LIBRE.modifiers.new("alisar", "SMOOTH")
m.factor, m.iterations = 0.5, 4
colgar(LIBRE, MANO2)
# La manga nace en la muñeca y va al codo (su eje Z).
MANGA = []
for n, a, b, ra, rb in (("punio_libre", -0.2, -0.75, 0.27, 0.31), ("manga_libre", -0.7, -2.0, 0.29, 0.38)):
    o = capsula(n, Vector((0, 0, a)), Vector((0, 0, b)), ra, VIOLETA, rb)
    colgar(o, MANO2)
    o.rotation_mode = "QUATERNION"
    MANGA.append(o)
HOMBRO = p3(618, 318, 0.25)
BRAZO_ALTO = capsula("brazo_libre", Vector((0, 0, 0)), Vector((0, 0, 2.2)), 0.36, VIOLETA, 0.4)
colgar(BRAZO_ALTO, MANO2)
BRAZO_ALTO.rotation_mode = "QUATERNION"
CODO_AFUERA = any(i.get("brazo") == "oreja" for i in T["indicaciones"])
BRAZO_ALTO.hide_render = GESTO0 != "bienvenida" and not MEDIO and not CODO_AFUERA  # en las otras lo tapa la capa

# ── La luz, la cripta y la cámara ────────────────────────────────────────────
fondo = bpy.data.materials.new("cripta")
fondo.use_nodes = True
nt = fondo.node_tree
nt.nodes.clear()
img = nt.nodes.new("ShaderNodeTexImage")
img.image = bpy.data.images.load(T["fondo"])
em, sal = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(img.outputs["Color"], em.inputs["Color"])
nt.links.new(em.outputs[0], sal.inputs["Surface"])
bm = bmesh.new()
uv = bm.loops.layers.uv.new()
cara = bm.faces.new([bm.verts.new(p3(*q, 6)) for q in (((-260, 700), (1092, 700), (1092, -130), (-260, -130)) if MEDIO else ((-60, 480), (892, 480), (892, -32), (-60, -32)))])
for l, c in zip(cara.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
    l[uv].uv = c
objeto("cripta", bm, fondo, suave=False)

for en, color, watts, tam in (
    ((2.5, -5, 3.5), (1, 0.75, 0.5), 260, 2.5), ((-4, -4, 0.5), (1, 0.55, 0.25), 110, 2),
    ((-3, 3, 2.5), (0.5, 0.2, 1), 260, 1.5), ((3.5, 3, 1.5), (0.5, 0.2, 1), 260, 1.5),
):  # fmt: skip
    l = bpy.data.lights.new("luz", "AREA")
    l.color, l.energy, l.size = color, watts, tam
    o = bpy.data.objects.new("luz", l)
    o.location = en
    o.rotation_euler = (Vector((0, 0, -0.3)) - Vector(en)).to_track_quat("-Z", "Y").to_euler()
    esc.collection.objects.link(o)
mundo = bpy.data.worlds.new("m")
esc.world = mundo
mundo.use_nodes = True
next(n for n in mundo.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (0.02, 0.016, 0.014, 1)
c = bpy.data.cameras.new("cam")
c.sensor_width, c.lens = 36, 36 * DIST / (W / 100)
if MEDIO:
    c.lens, c.shift_y = c.lens * 0.654, -56 / W
cam = bpy.data.objects.new("cam", c)
cam.location, cam.rotation_euler = CAM, (math.pi / 2, 0, 0)
esc.collection.objects.link(cam)
esc.camera = cam

# ── La voz: cuánto se abre la boca en cada cuadro ────────────────────────────
with wave.open(T["voz"]) as w:
    sr = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
N = math.ceil(T["dura"] * FPS)
SUB = 4  # medidas por cuadro
vent = int(sr * 0.032)
fuerza = np.zeros(N * SUB)
frec = np.fft.rfftfreq(vent, 1 / sr)
vocal, silba = (frec > 250) & (frec < 2200), frec > 3500
for i in range(N * SUB):
    ini = int((i / (FPS * SUB)) * sr) - vent // 2
    tr = np.zeros(vent)
    a, b = max(0, ini), min(len(x), ini + vent)
    if b > a:
        tr[a - ini : b - ini] = x[a:b]
    esp = np.abs(np.fft.rfft(tr * np.hanning(vent))) ** 2
    fuerza[i] = math.sqrt(esp[vocal].sum()) * (1 - 0.5 * esp[silba].sum() / (esp.sum() + 1e-9))
db = 20 * np.log10(fuerza / np.percentile(fuerza, 95) + 1e-6)
abre = np.clip((db + 19) / 19, 0, 1) ** 1.5
abre = np.convolve(abre, np.hanning(SUB + 3) / np.hanning(SUB + 3).sum(), "same")
# Abre rápido y cierra un poco más lento; y se adelanta un cuadro, como una boca de verdad.
boca, v = [], 0.0
for f in range(N):
    meta = float(abre[min(len(abre) - 1, (f + 1) * SUB)])
    v += (meta - v) * (0.85 if meta > v else 0.65)
    boca.append(v)


def suave(v, sigma):
    """Saca lo brusco sin correr el gesto de lugar (los extremos se repiten)."""
    n = int(4 * sigma)
    k = np.exp(-0.5 * (np.arange(-n, n + 1) / sigma) ** 2)
    return np.convolve(np.pad(np.asarray(v, float), n, "edge"), k / k.sum(), "valid")


lento = suave(boca, 6)  # la energía de la voz, no cada sílaba
lento -= lento[0]

# ── Las indicaciones ─────────────────────────────────────────────────────────
DEF = {"gira": 0, "asiente": 0, "ladea": 0, "mx": 0, "mz": 0, "acerca": 0, "mano": 0}
claves = {k: [] for k in DEF}
for ind in T["indicaciones"]:
    d = dict(ind)
    if "mira" in d:
        d["mx"], d["mz"] = d.pop("mira")
    for k in DEF:
        if k in d:
            claves[k].append((d["a"], float(d[k])))


def en(k, t):
    p = claves[k] or [(0, DEF[k])]
    if t <= p[0][0]:
        return p[0][1]
    for (t0, a), (t1, b) in zip(p, p[1:]):
        if t <= t1:
            # La mirada llega rápido (los ojos saltan); la cabeza, suave.
            u = (t - t0) / (t1 - t0)
            u = min(1, max(0, (u - 0.6) / 0.4)) if k in ("mx", "mz") else u
            return a + (b - a) * u * u * (3 - 2 * u)
    return p[-1][1]


rad = math.radians
# La cabeza y el cuerpo nunca frenan en seco entre una indicación y la otra.
CURVA = {k: suave([en(k, f / FPS) for f in range(N)], 5) for k in ("gira", "asiente", "ladea", "acerca", "mano")}
for v in CURVA.values():
    v -= v[0] * np.exp(-np.arange(N) / 8)  # el primer cuadro es la pose exacta
# El brazo: cada gesto está listo en su segundo y tarda ~1,25 s en llegar (más rápido, LTX deshace la mano); mientras, se queda.
gestos = [(i["a"], i["brazo"], i.get("tarda", 1.25)) for i in T["indicaciones"] if "brazo" in i] or [(0, "pecho", 0)]
BRAZO = np.zeros((N, 20))
for f in range(N):
    t, v = f / FPS, numeros(GESTOS[gestos[0][1]])
    for (t0, *_), (t1, g, tarda) in zip(gestos, gestos[1:]):
        u = mezcla(t, max(t0, t1 - tarda), t1)
        v = v + (numeros(GESTOS[g]) - v) * u
        v[1] -= 0.25 * math.sin(math.pi * u)  # pasa por delante del cuerpo
    BRAZO[f] = v
BRAZO = np.stack([suave(c, 2.5) for c in BRAZO.T], 1)
BRAZO += (numeros(GESTOS[gestos[0][1]]) - BRAZO[0]) * np.exp(-np.arange(N) / 6)[:, None]
if T.get("articula"):
    sys.path.insert(0, str(Path(__file__).parent))
    from brazo import recorrido

    BRAZO = recorrido(np.array(HOMBRO), lambda g: numeros(GESTOS[g]), gestos, lento, N, FPS)
vuela = 0 * BRAZO[:, 2] if T.get("articula") else np.clip((BRAZO[:, 2] - BRAZO[0, 2]) / 0.6, 0, 1)
LIBRE.shape_key_add(name="Basis")
cerrada = 0.0
for f in range(N):
    t, c = f / FPS, f + 1
    # Entre sílabas se junta apenas; en una pausa cierra del todo (en 4 o 5 cuadros).
    meta = 1 - mezcla(boca[f], 0, 0.4)
    cerrada += (meta - cerrada) * (0.45 if meta > cerrada else 0.8)
    abre_k.value = boca[f]
    cierra_k.value = cerrada * min(1, t / 0.25)
    cierra_k.keyframe_insert("value", frame=c)
    abre_k.keyframe_insert("value", frame=c)
    res = math.sin(t * 2 * math.pi / 3.6)  # respira
    CABEZA.rotation_euler = (
        rad(CURVA["asiente"][f] + 5 * lento[f] + 0.5 * res),
        rad(CURVA["ladea"][f] + 0.6 * math.sin(t * 1.7)),
        rad(CURVA["gira"][f] + 0.8 * math.sin(t * 1.1)),
    )
    CABEZA.keyframe_insert("rotation_euler", frame=c)
    ac = CURVA["acerca"][f]
    CUERPO.rotation_euler = (rad(3 * ac + 0.25 * res), 0, rad(0.3 * CURVA["gira"][f]))
    CUERPO.keyframe_insert("rotation_euler", frame=c)
    ma = CURVA["mano"][f]
    MANO.rotation_euler = (rad(-2 * ma), rad(1.2 * ma + 0.8 * lento[f]), 0)
    MANO.keyframe_insert("rotation_euler", frame=c)
    # El micrófono acompaña a la boca: lo que se corre el mentón, menos lo que ya giró el cuerpo.
    menton = CABEZA.rotation_euler.to_matrix() @ Vector((0, -1.0, 0.35)) - Vector((0, -1.0, 0.35))
    MANO.delta_location = (0.7 * menton.x, min(0, menton.y) * 0.8, 0.45 * menton.z)
    MANO.keyframe_insert("delta_location", frame=c)
    v = BRAZO[f].copy()
    v[2] += 0.1 * lento[f] * vuela[f]  # la mano marca lo que dice, sin saltar con cada sílaba
    v[8] += 0.18 * lento[f] * vuela[f]
    k = LIBRE.shape_key_add(name=f"f{c}", from_mix=False)
    k.data.foreach_set("co", puntos(v).ravel())
    for cuadro, valor in ((c - 1, 0), (c, 1), (c + 1, 0)):
        k.value = valor
        k.keyframe_insert("value", frame=cuadro)
    eje = (Vector(v[0:3]) - Vector(v[3:6])).normalized()
    for o in MANGA:
        o.location, o.rotation_quaternion = Vector(v[0:3]), eje.to_track_quat("Z", "Y")
        o.keyframe_insert("location", frame=c)
        o.keyframe_insert("rotation_quaternion", frame=c)
    codo = Vector(v[0:3]) - eje * 2.05
    alto = HOMBRO - codo
    BRAZO_ALTO.location, BRAZO_ALTO.rotation_quaternion = codo, alto.to_track_quat("Z", "Y")
    BRAZO_ALTO.scale = (1, 1, alto.length / 2.2)
    for canal in ("location", "rotation_quaternion", "scale"):
        BRAZO_ALTO.keyframe_insert(canal, frame=c)
    for o in OJOS:
        o.delta_location = (0.09 * en("mx", t), 0, 0.06 * en("mz", t))
        o.keyframe_insert("delta_location", frame=c)

for b in (LIBRE.data.shape_keys.animation_data.action.layers[0].strips[0].channelbags[0],):
    for fc in b.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"

r = esc.render
r.engine = "BLENDER_EEVEE"
r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, 100
r.fps, esc.frame_start, esc.frame_end = FPS, 1, N
r.image_settings.file_format = "PNG"
esc.eevee.taa_render_samples = 32
esc.view_settings.view_transform = "Standard"
sal = Path(T["salida"])
sal.mkdir(parents=True, exist_ok=True)
(sal / "boca.json").write_text(json.dumps([round(b, 3) for b in boca]))
bpy.ops.wm.save_as_mainfile(filepath=str(sal / "calabaza.blend"))
if T.get("cuadros"):
    for f in T["cuadros"]:
        esc.frame_set(f)
        r.filepath = str(sal / f"prueba_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
else:
    r.filepath = str(sal / "c_")
    bpy.ops.render.render(animation=True)
