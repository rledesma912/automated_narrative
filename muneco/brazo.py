"""Spec-910: el brazo libre con articulaciones de verdad. Python puro: lo prueba el sitio y lo usa Blender.

Un gesto se guarda como lo haría un cuerpo: dónde está el codo (respecto del hombro), hacia dónde va el
antebrazo, y tres ángulos de la mano respecto de él: giro (pronación), flexión y desvío. Se mueve
interpolando eso y no puntos sueltos: la muñeca hace un arco y la mano nunca se da vuelta de golpe.
"""

import math

ANTEBRAZO = 2.05
# Hasta dónde llega una muñeca (grados): giro, flexión (+ hacia la palma), desvío (+ hacia el pulgar).
LIMITES = ((-80, 80), (-45, 50), (-28, 18))
DE_LA_FOTO = ("pecho", "senala")  # calcados de su imagen: no se tocan


def mas(a, b, k=1.0):
    return tuple(x + y * k for x, y in zip(a, b, strict=True))


def por(a, k):
    return tuple(x * k for x in a)


def punto(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def cruz(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def largo(a):
    return math.sqrt(punto(a, a))


def uni(a):
    return por(a, 1 / largo(a))


def corta(x, a, b):
    return min(b, max(a, x))


def rota(v, eje, g):
    a = math.radians(g)
    r = mas(por(v, math.cos(a)), cruz(eje, v), math.sin(a))
    return mas(r, eje, punto(eje, v) * (1 - math.cos(a)))


def neutro(hombro, codo, e):
    """Hacia dónde apunta el pulgar sin girar la muñeca: al hombro."""
    c = mas(hombro, codo, -1)
    return uni(mas(c, e, -punto(c, e)))


def mano(c, e, giro, flex, desvio):
    """Hacia dónde van los dedos y el pulgar."""
    u = rota(c, e, giro)
    d = cruz(u, e)
    a, b = math.radians(flex), math.radians(desvio)
    recto = mas(por(e, math.cos(a)), d, -math.sin(a))
    return mas(por(recto, math.cos(b)), u, math.sin(b)), mas(
        por(u, math.cos(b)), recto, -math.sin(b)
    )


def angulos(hombro, codo, e, dedos, pulgar):
    """Los tres ángulos que mejor dan esa mano."""
    f = uni(dedos)
    p = uni(mas(pulgar, f, -punto(pulgar, f)))
    c = neutro(hombro, codo, e)
    mejor = None
    for k in range(720):
        g = -180 + k * 0.5
        u = rota(c, e, g)
        d = cruz(u, e)
        des = math.degrees(math.asin(corta(punto(f, u), -1, 1)))
        fle = math.degrees(math.atan2(-punto(f, d), punto(f, e)))
        error = largo(mas(mano(c, e, g, fle, des)[1], p, -1))
        if mejor is None or error < mejor[0]:
            mejor = (error, g, fle, des)
    return mejor[1:]


def slerp(a, b, u):
    w = math.acos(corta(punto(a, b), -1, 1))
    if w < 1e-4:
        return a
    return por(mas(por(a, math.sin((1 - u) * w)), b, math.sin(u * w)), 1 / math.sin(w))


def tramo(u, a, b):
    """De a a b del recorrido, arrancando y frenando como un músculo (mínimo tirón)."""
    x = corta((u - a) / (b - a), 0.0, 1.0)
    return x**3 * (10 - 15 * x + 6 * x * x)


def preparar(hombro, v, libre=False):
    """De los 20 números de un gesto a cuerpo. `libre`: la pose de la foto, sin límites."""
    v = [float(x) for x in v]
    m = tuple(v[0:3])
    e = uni(mas(m, v[3:6], -1))
    codo = mas(m, e, -ANTEBRAZO)
    ang = angulos(hombro, codo, e, v[6:9], v[9:12])
    if not libre:
        ang = tuple(corta(x, *lim) for x, lim in zip(ang, LIMITES, strict=True))
    al = mas(codo, hombro, -1)
    return {"al": uni(al), "largo": largo(al), "e": e, "ang": ang, "dedos": tuple(v[12:20])}


def pasar(a, b, u):
    """El cuadro `u` del pase. El codo va primero, después el antebrazo, la mano y al final los dedos."""
    s = math.sin(math.pi * tramo(u, 0, 1))
    cod, ant, gir, mun, ded = (
        tramo(u, *r) for r in ((0, 0.8), (0.03, 0.88), (0.05, 0.92), (0.12, 1), (0.12, 0.95))
    )
    amplio = min(1.0, math.acos(corta(punto(a["e"], b["e"]), -1, 1)))
    ang = [x + (y - x) * k for x, y, k in zip(a["ang"], b["ang"], (gir, mun, mun), strict=True)]
    ang[1] += 14 * s * amplio  # la mano cuelga un poco mientras sube
    dedos = [x + (y - x) * ded for x, y in zip(a["dedos"], b["dedos"], strict=True)]
    dedos[:4] = [corta(x + 0.1 * s * amplio, 0, 1) for x in dedos[:4]]
    return {
        "al": slerp(a["al"], b["al"], cod),
        "largo": a["largo"] + (b["largo"] - a["largo"]) * cod,
        "e": slerp(a["e"], b["e"], ant),
        "ang": tuple(ang),
        "dedos": tuple(dedos),
    }


def armar(hombro, x, energia=0.0):
    """Vuelve a los 20 números. `energia`: la voz mueve apenas el antebrazo y la muñeca."""
    codo = mas(hombro, x["al"], x["largo"])
    e = uni(mas(x["e"], (0, -0.05, 0.03), energia))
    g, fle, des = x["ang"]
    f, u = mano(neutro(hombro, codo, e), e, g, fle + 7 * energia, des)
    return [*mas(codo, e, ANTEBRAZO), *codo, *f, *u, *x["dedos"]]


def recorrido(hombro, numeros, gestos, energia, n, fps):
    """El brazo cuadro por cuadro. `gestos`: (segundo en que está listo, cuál, cuánto tarda)."""
    hombro = tuple(float(x) for x in hombro)
    poses = [
        preparar(hombro, numeros(g), libre=i == 0 or g in DE_LA_FOTO)
        for i, (_, g, _) in enumerate(gestos)
    ]
    sale = []
    for f in range(n):
        t, x, vivo = f / fps, poses[0], 0.0
        for i, ((t0, *_), (t1, _, tarda)) in enumerate(zip(gestos, gestos[1:], strict=False)):
            a = max(t0, t1 - tarda)
            if t > a:
                u = min(1.0, (t - a) / max(t1 - a, 1e-3))
                x = pasar(poses[i], poses[i + 1], u) if u < 1 else poses[i + 1]
                va, viene = (0 if gestos[j][1] == "pecho" else 1 for j in (i, i + 1))
                vivo = va + (viene - va) * tramo(u, 0, 1)
        sale.append(armar(hombro, x, float(energia[f]) * vivo))
    return sale
