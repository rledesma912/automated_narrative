"""Spike de climas: niebla, relámpago, velas, lluvia y hojas por capas (numpy + OpenCV, sin GPU) sobre
las tomas ya hechas. Las capas siguen de una toma a la otra: el clima no salta en los cortes.
Uso: <python con numpy y cv2> s0c_climas.py <niebla|tormenta|lluvia|hojas> [--cuadro N]"""
import math
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

S = Path(__file__).parent / "salidas/s0v"
C = Path(__file__).parent / "salidas/s0c"
FPS = 24
CRIPTA = [(S / f"parte_{i}_s11.mp4", C / f"m_parte_{i}_s11.mp4") for i in range(1, 6)]
PUERTA = [(C / f"puerta_{i}.mp4", C / f"m_puerta_{i}.mp4") for i in (1, 2)]
rng = np.random.default_rng(7)


def ruido(w, h, octavas, base, semilla):
    """Ruido suave que se repite a los lados (para que la niebla corra sin costura), 0..1."""
    r = np.random.default_rng(semilla)
    out = np.zeros((h, w), np.float32)
    for o in range(octavas):
        n = base * 2**o
        g = r.random((max(2, n * h // w), n)).astype(np.float32)
        g = np.concatenate([g, g, g], 1)
        out += cv2.resize(g, (w * 3, h), interpolation=cv2.INTER_CUBIC)[:, w:2 * w] / 2**o
    return (out - out.min()) / (out.max() - out.min())


class Niebla:
    def __init__(self, w, h, color, fuerza, piso):
        self.w, self.h, self.color, self.f = w, h, np.float32(color), fuerza
        self.a, self.b = ruido(w * 2, h, 5, 9, 1), ruido(w * 2, h, 5, 13, 2)
        y = np.linspace(0, 1, h, dtype=np.float32)[:, None]
        self.alto = np.clip((y - piso) / (1 - piso), 0, 1) ** 1.3

    def capa(self, t, v):
        W = self.w * 2
        a = np.roll(self.a, int(t * v) % W, 1)[:, : self.w]
        b = np.roll(self.b, -int(t * v * 0.6) % W, 1)[:, : self.w]
        d = np.clip(((a + b) * 0.5 - 0.36) * 3.4, 0, 1)
        return d * self.alto * self.f


def velo(im, alfa, color):
    return im * (1 - alfa[..., None]) + np.float32(color) * alfa[..., None]


class Lluvia:
    """Trazos que caen, más chicos y lentos los lejanos."""

    def __init__(self, w, h, n, largo, vel, grosor, inclina):
        self.w, self.h, self.l, self.v, self.g, self.k = w, h, largo, vel, grosor, inclina
        self.x = rng.random(n) * (w + 300)
        self.y = rng.random(n) * (h + 200)
        self.s = rng.uniform(0.75, 1.25, n)

    def capa(self, t):
        c = np.zeros((self.h, self.w), np.uint8)
        y = (self.y + t * self.v * self.s) % (self.h + 200) - 100
        # la x cambia en cada pasada, para que no caigan siempre en la misma línea
        vuelta = np.floor((self.y + t * self.v * self.s) / (self.h + 200))
        x = (self.x + vuelta * 377.7) % (self.w + 300) - 150 - y * self.k
        for xi, yi, si in zip(x + 80, y, self.s):
            L = self.l * si
            cv2.line(c, (int((xi + L * self.k) * 8), int((yi - L) * 8)), (int(xi * 8), int(yi * 8)), int(150 * si), self.g, cv2.LINE_AA, 3)
        return cv2.GaussianBlur(c, (0, 0), 0.6 * self.g).astype(np.float32) / 255


def hoja(tipo):
    """Una hoja seca dibujada: forma con puntas, nervadura y manchas. BGR + alfa."""
    n = 160
    im = np.zeros((n, n, 4), np.uint8)
    r = np.random.default_rng(tipo)
    col = [(22, 60, 118), (18, 44, 92), (24, 84, 142), (20, 36, 66)][tipo % 4]
    pts = []
    for k in range(60):
        a = 2 * math.pi * k / 60
        if tipo % 2:  # lobulada, como de roble
            rad = 1 - 0.22 * math.cos(6 * a) + r.uniform(-0.03, 0.03)
            x, y = math.sin(a) * 34 * rad, -math.cos(a) * 60 * rad
        else:  # ovalada con punta
            x, y = math.sin(a) * 30 * (1 - 0.35 * math.cos(a)) * r.uniform(0.94, 1.04), -math.cos(a) * 64
        pts.append((80 + x, 80 + y))
    cv2.fillPoly(im, [np.int32(pts)], (*col, 255), cv2.LINE_AA)
    osc = tuple(int(c * 0.5) for c in col)
    cv2.line(im, (80, 22), (80, 156), (*osc, 255), 3, cv2.LINE_AA)
    for y in range(40, 130, 16):
        for s in (-1, 1):
            cv2.line(im, (80, y + 10), (80 + s * 24, y - 6), (*osc, 255), 1, cv2.LINE_AA)
    m = cv2.resize(r.random((9, 9)).astype(np.float32), (n, n), interpolation=cv2.INTER_CUBIC)
    im[..., :3] = np.clip(im[..., :3] * (0.6 + 0.7 * m[..., None]), 0, 255)
    return im


HOJAS = [hoja(i) for i in range(4)]


class Hojas:
    def __init__(self, w, h, n, tam, vel, desenfoque):
        self.w, self.h, self.vel, self.d = w, h, vel, desenfoque
        self.p = [dict(x=rng.random() * (w + 600), y=rng.random() * h * 0.95, s=rng.uniform(*tam), v=rng.uniform(0.7, 1.4),
                       f=rng.random(6) * 6.28, g=rng.uniform(1.5, 4.5), i=int(rng.integers(4))) for _ in range(n)]

    def pintar(self, im, t, luz):
        rafaga = t + 0.35 * math.sin(t * 0.9) + 0.15 * math.sin(t * 2.3)
        capa = np.zeros((self.h, self.w, 4), np.uint8)
        for p in self.p:
            av = p["x"] + rafaga * self.vel * p["v"]
            vuelta = av // (self.w + 600)
            x = av % (self.w + 600) - 300
            y = (p["y"] + vuelta * 211) % (self.h * 0.95) + 60 * math.sin(t * 1.6 * p["v"] + p["f"][0]) + 0.10 * x
            a = p["f"][1] + t * p["g"]
            e1 = p["s"] / 160 * (0.25 + 0.75 * abs(math.cos(t * p["g"] * 0.8 + p["f"][2])))
            e2 = p["s"] / 160
            R = np.float32([[math.cos(a) * e1, -math.sin(a) * e2, 0], [math.sin(a) * e1, math.cos(a) * e2, 0]])
            R[:, 2] = np.float32([x, y]) - R[:, :2] @ np.float32([80, 80])
            cv2.warpAffine(HOJAS[p["i"]], R, (self.w, self.h), dst=capa, flags=cv2.INTER_AREA, borderMode=cv2.BORDER_TRANSPARENT)
        # desenfoque de movimiento hacia el costado
        k = max(3, int(self.vel / FPS * 0.35)) | 1
        c = cv2.blur(capa.astype(np.float32), (k, 1))
        if self.d:
            c = cv2.GaussianBlur(c, (0, 0), self.d)
        alfa = c[..., 3:] / 255
        return im * (1 - alfa) + c[..., :3] * luz


def destello(t, golpes):
    """Brillo de los relámpagos: dos golpes cortos y una cola."""
    v = 0.0
    for g in golpes:
        d = t - g
        if 0 <= d < 0.9:
            v = max(v, (1.0 if d < 0.06 else 0.25 if d < 0.12 else 0.9 if d < 0.18 else 0) or 0.75 * math.exp(-(d - 0.18) * 7))
    return v


def luz_fria(im, f):
    """El relámpago aclara en azul lo oscuro del fondo, sin quemar lo que ya tiene luz."""
    if not f:
        return im
    L = np.clip(im.mean(2, keepdims=True) / 255 * 4.2, 0, 0.75) + 0.10
    fria = np.float32([1.0, 0.82, 0.74]) * f * L * 0.62
    return 255 - (255 - im) * (1 - fria)


def velas(im, t, m):
    """Las velas titilan: solo lo tibio y claro del fondo, cada zona con su ritmo."""
    w = im.shape[1]
    b, r = im[..., 0], im[..., 2]
    tibio = np.clip((r - b - 25) / 70, 0, 1) * (1 - m)
    x = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    tit = 0.20 * np.sin(t * 7 + x * 19) + 0.14 * np.sin(t * 12.3 + x * 41) + 0.10 * np.sin(t * 19.1 - x * 30)
    return im * (1 + tibio * tit)[..., None]


def cuadros(pares):
    for vid, mas in pares:
        a, b = cv2.VideoCapture(str(vid)), cv2.VideoCapture(str(mas))
        ult = None
        while True:
            ok, im = a.read()
            if not ok:
                break
            ok2, m = b.read()
            ult = m if ok2 else ult
            m = ult[..., 0].astype(np.float32) / 255
            yield im.astype(np.float32), cv2.resize(m, (im.shape[1], im.shape[0]))


def main():
    modo = sys.argv[1]
    solo = int(sys.argv[sys.argv.index("--cuadro") + 1]) if "--cuadro" in sys.argv else None
    pares = CRIPTA if modo in ("niebla", "tormenta") else PUERTA
    salida, enc, n, t0 = C / f"clima_{modo}.mp4", None, 0, time.monotonic()
    E = {}
    for im, m in cuadros(pares):
        h, w = im.shape[:2]
        if not E:
            fria, calida = (112, 100, 92), (92, 98, 112)
            E = dict(n1=Niebla(w, h, 0, 0.95, -0.15), n2=Niebla(w, h, 0, 0.7, 0.42),
                     l1=Lluvia(w, h, 800, 26, 900, 1, 0.12), l2=Lluvia(w, h, 260, 70, 1700, 1, 0.14), l3=Lluvia(w, h, 22, 150, 2400, 2, 0.16),
                     h1=Hojas(w, h, 34, (26, 48), 420, 0.6), h2=Hojas(w, h, 11, (54, 95), 700, 1.2))
        t = n / FPS
        if solo is not None and n != solo:
            n += 1
            continue
        M = m[..., None]
        if modo in ("niebla", "tormenta"):
            im = velas(im, t, m)
            f = destello(t, (3.2, 12.6, 21.5)) if modo == "tormenta" else 0
            atras = velo(im, E["n1"].capa(t, 38) * (0.55 if modo == "tormenta" else 1), calida if modo == "niebla" else fria)
            atras = luz_fria(atras, f)
            fig = im * (1 + 0.45 * f)
            if f:  # el borde de la figura recibe la luz de atrás
                borde = np.clip(m - cv2.GaussianBlur(cv2.erode(m, np.ones((7, 7))), (0, 0), 4), 0, 1)[..., None]
                fig = fig + borde * np.float32([190, 160, 150]) * f
            im = atras * (1 - M) + fig * M
            im = velo(im, E["n2"].capa(t + 40, 62) * (0.6 if modo == "tormenta" else 1), (calida if modo == "niebla" else fria))
        elif modo == "lluvia":
            f = destello(t, (4.4, 11.8))
            borde = np.clip(m - cv2.GaussianBlur(cv2.erode(m, np.ones((7, 7))), (0, 0), 4), 0, 1)[..., None]
            lum = (im.mean(2) / 255)
            atras = im * 0.86
            atras = velo(atras, E["n1"].capa(t, 30) * 0.45, (96, 80, 70))
            # la lluvia se ve más donde hay luz detrás
            atras = atras + (E["l1"].capa(t) * (38 + 190 * lum))[..., None] * np.float32([1.05, 1, 0.95])
            atras = luz_fria(atras, f)
            fig = im * (0.92 + 0.4 * f) + borde * np.float32([200, 170, 150]) * (0.10 + 0.45 * f)
            im = atras * (1 - M) + fig * M
            im = im + (E["l2"].capa(t) * 85 + E["l3"].capa(t) * 40)[..., None] * np.float32([1.05, 1, 0.95]) * (1 + f)
        else:
            atras = E["h1"].pintar(velo(im, E["n1"].capa(t, 90) * 0.3, (90, 82, 76)), t, 1.35)
            im = atras * (1 - M) + im * M
            im = E["h2"].pintar(im, t, 1.2)
        im = np.clip(im + rng.normal(0, 1.6, (h, w, 1)), 0, 255).astype(np.uint8)
        if solo is not None:
            cv2.imwrite(str(C / f"prueba_{modo}_{solo}.jpg"), im)
            return
        if enc is None:
            lista = C / f"lista_{modo}.txt"
            lista.write_text("".join(f"file '{v.resolve()}'\n" for v, _ in pares))
            enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
                                    "-f", "concat", "-safe", "0", "-i", str(lista), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p",
                                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(salida)], stdin=subprocess.PIPE)
        enc.stdin.write(im.tobytes())
        n += 1
    enc.stdin.close()
    enc.wait()
    print(modo, n, "cuadros", round(time.monotonic() - t0, 1), "s", flush=True)


main()
