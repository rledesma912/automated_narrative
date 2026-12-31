"""Spec-910: el brazo libre con articulaciones de verdad.

Un gesto se guarda como lo haría un cuerpo: dónde está el codo (respecto del hombro), hacia dónde va el
antebrazo, y tres ángulos de la mano respecto de él: giro (pronación), flexión y desvío. Se mueve
interpolando eso y no puntos sueltos: la muñeca hace un arco y la mano nunca se da vuelta de golpe.
"""
import math

import numpy as np

ANTEBRAZO = 2.05
# Hasta dónde llega una muñeca (grados): giro, flexión (+ hacia la palma), desvío (+ hacia el pulgar).
LIMITES = ((-80, 80), (-45, 50), (-28, 18))


def uni(v):
    return v / np.linalg.norm(v)


def rota(v, eje, g):
    a = math.radians(g)
    return v * math.cos(a) + np.cross(eje, v) * math.sin(a) + eje * eje.dot(v) * (1 - math.cos(a))


def neutro(hombro, codo, e):
    """Hacia dónde apunta el pulgar sin girar la muñeca: al hombro."""
    c = hombro - codo
    return uni(c - e * c.dot(e))


def angulos(hombro, codo, e, F, U):
    F = uni(F)
    U = uni(U - F * U.dot(F))
    c = neutro(hombro, codo, e)
    # F = e·cos(d)cos(x) − D1·cos(d)sin(x) + U1·sin(d), con U perpendicular: se busca el giro que lo cumple.
    mejor = None
    for g in np.arange(-180, 180, 0.5):
        U1 = rota(c, e, g)
        D1 = np.cross(U1, e)
        d = math.degrees(math.asin(np.clip(F.dot(U1), -1, 1)))
        x = math.degrees(math.atan2(-F.dot(D1), F.dot(e)))
        err = np.linalg.norm(mano(c, e, g, x, d)[1] - U)
        if mejor is None or err < mejor[0]:
            mejor = (err, g, x, d)
    return np.array(mejor[1:])


def mano(c, e, giro, flex, desvio):
    U1 = rota(c, e, giro)
    D1 = np.cross(U1, e)
    a, b = math.radians(flex), math.radians(desvio)
    recto = e * math.cos(a) - D1 * math.sin(a)
    return recto * math.cos(b) + U1 * math.sin(b), U1 * math.cos(b) - recto * math.sin(b)


def slerp(a, b, u):
    w = math.acos(np.clip(a.dot(b), -1, 1))
    return a if w < 1e-4 else (a * math.sin((1 - u) * w) + b * math.sin(u * w)) / math.sin(w)


def tramo(u, a, b):
    """De a a b del recorrido, arrancando y frenando como un músculo (mínimo tirón)."""
    x = min(1.0, max(0.0, (u - a) / (b - a)))
    return x**3 * (10 - 15 * x + 6 * x * x)


def preparar(hombro, v, libre=False):
    """De los 20 números de un gesto a cuerpo. `libre`: la pose de la foto, sin límites."""
    m = v[0:3]
    e = uni(m - v[3:6])
    codo = m - e * ANTEBRAZO
    ang = angulos(hombro, codo, e, v[6:9], v[9:12])
    if not libre:
        justo = np.array([np.clip(x, *lim) for x, lim in zip(ang, LIMITES)])
        if abs(justo - ang).max() > 1:
            print("BRAZO fuera de límite:", ang.round(), "→", justo.round())
        ang = justo
    al = codo - hombro
    return {"al": uni(al), "largo": np.linalg.norm(al), "e": e, "ang": ang, "dedos": v[12:20].copy()}


def pasar(A, B, u):
    """El cuadro `u` del pase. El codo va primero, después el antebrazo, la mano y al final los dedos."""
    s = math.sin(math.pi * tramo(u, 0, 1))
    cod, ant, gir, mun, ded = (tramo(u, *r) for r in ((0, 0.8), (0.03, 0.88), (0.05, 0.92), (0.12, 1), (0.12, 0.95)))
    amplio = min(1.0, math.acos(np.clip(A["e"].dot(B["e"]), -1, 1)) / 1.0)
    ang = A["ang"] + (B["ang"] - A["ang"]) * np.array([gir, mun, mun])
    ang[1] += 14 * s * amplio  # la mano cuelga un poco mientras sube
    dedos = A["dedos"] + (B["dedos"] - A["dedos"]) * ded
    dedos[:4] = np.clip(dedos[:4] + 0.1 * s * amplio, 0, 1)
    return {"al": slerp(A["al"], B["al"], cod), "largo": A["largo"] + (B["largo"] - A["largo"]) * cod,
            "e": slerp(A["e"], B["e"], ant), "ang": ang, "dedos": dedos}  # fmt: skip


def armar(hombro, X, energia=0.0):
    """Vuelve a los 20 números. `energia`: la voz mueve apenas el antebrazo y la muñeca."""
    codo = hombro + X["al"] * X["largo"]
    e = uni(X["e"] + np.array([0, -0.05, 0.03]) * energia)
    g, x, d = X["ang"]
    F, U = mano(neutro(hombro, codo, e), e, g, x + 7 * energia, d)
    return np.concatenate([codo + e * ANTEBRAZO, codo, F, U, X["dedos"]])


def recorrido(hombro, numeros, gestos, energia, n, fps):
    P = [preparar(hombro, numeros(g), libre=i == 0 or g in ("pecho", "senala")) for i, (_, g, _) in enumerate(gestos)]
    sale = np.zeros((n, 20))
    for f in range(n):
        t, X = f / fps, P[0]
        vivo = 0.0
        for i, ((t0, *_), (t1, g, tarda)) in enumerate(zip(gestos, gestos[1:])):
            a = max(t0, t1 - tarda)
            if t > a:
                u = min(1.0, (t - a) / max(t1 - a, 1e-3))
                X = pasar(P[i], P[i + 1], u) if u < 1 else P[i + 1]
                quieta = [gestos[j][1] in ("pecho",) for j in (i, i + 1)]
                vivo = (0 if quieta[0] else 1) + ((0 if quieta[1] else 1) - (0 if quieta[0] else 1)) * tramo(u, 0, 1)
        sale[f] = armar(hombro, X, energia[f] * vivo)
    return sale
