"""Lo que hace Python con las imágenes (Spec-790 D15: ComfyUI hace una sola cosa por llamada;
el resto, acá). Puro Pillow, sin GPU. Sale de los spikes E3c, E4 (ronda 2), C3, C5 y C5c, y de
los de la Spec-820 (S0–S2: la luz de Yael, la composición y la guía de la foto única).
"""

from __future__ import annotations

import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageStat

from src.application.services.miniatura.arte import Arte, Plantilla


# ── básicos ─────────────────────────────────────────────────────────────────────
def dilatar(m: Image.Image, radio: int) -> Image.Image:
    while radio > 0:
        paso = min(radio, 4)
        m = m.filter(ImageFilter.MaxFilter(paso * 2 + 1))
        radio -= paso
    return m


def erosionar(m: Image.Image, radio: int) -> Image.Image:
    while radio > 0:
        paso = min(radio, 4)
        m = m.filter(ImageFilter.MinFilter(paso * 2 + 1))
        radio -= paso
    return m


def anillo(m: Image.Image, ancho: int) -> Image.Image:
    return ImageChops.subtract(dilatar(m, ancho), m)


def lum(img: Image.Image, m: Image.Image | None = None) -> float:
    return ImageStat.Stat(img.convert("L"), m).mean[0]


def cuanto(m: Image.Image, area: Image.Image) -> float:
    """Fracción de `area` (0–255) que cae dentro de `m`."""
    inter = ImageChops.multiply(m, area).histogram()
    tot = area.histogram()
    s_tot = sum(i * c for i, c in enumerate(tot))
    return sum(i * c for i, c in enumerate(inter)) / 255 / s_tot if s_tot else 0.0


# ── escenario (E3c) ───────────────────────────────────────────────────────────────
def scribble(boceto: Image.Image) -> Image.Image:
    """T6.6: el boceto de Yael (líneas oscuras sobre un fondo cualquiera) → líneas blancas sobre
    negro, como espera el ControlNet. El fondo es la mediana (casi todo el lienzo)."""
    gris = ImageOps.grayscale(boceto)
    fondo = ImageStat.Stat(gris).median[0]
    return gris.point(
        lambda v: max(0, min(255, int((fondo - v) * 255 / max(fondo - 20, 1))))
    ).convert("RGB")


def oscurecer_escenario(im: Image.Image, arte: Arte) -> Image.Image:
    """La curva antes de «fotografiarlo»: medios tonos hacia abajo y luces recortadas."""
    g, t = arte.escenario.gamma, arte.escenario.techo
    lut = [round(255 * t * (v / 255) ** g) for v in range(256)]
    return im.convert("RGB").point(lut * 3)


def lienzo_rgba(im: Image.Image, arte: Arte) -> Image.Image:
    """Como `lienzo`, pero conserva el alfa (el mismo encuadre que el escenario)."""
    return ImageOps.fit(
        im.convert("RGBA"), (arte.lienzo.ancho, arte.lienzo.alto), Image.Resampling.LANCZOS
    )


def lienzo(im: Image.Image, arte: Arte, espejo: bool = False) -> Image.Image:
    out = ImageOps.fit(
        im.convert("RGB"), (arte.lienzo.ancho, arte.lienzo.alto), Image.Resampling.LANCZOS
    )
    return ImageOps.mirror(out) if espejo else out


# ── recorte (E2) ──────────────────────────────────────────────────────────────────
def con_alfa(im: Image.Image, mascara: Image.Image) -> Image.Image:
    rgba = im.convert("RGB").copy()
    rgba.putalpha(mascara.convert("L").resize(im.size))
    return rgba


# ── la figura en el cuadro (C3) ───────────────────────────────────────────────────
def figura_recortada(fig: Image.Image, recorte: float) -> Image.Image:
    f = fig.convert("RGBA")
    caja = f.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if caja:
        f = f.crop(caja)
    if recorte < 1:
        f = f.crop((0, 0, f.width, round(f.height * recorte)))
    return f


def apoyo(fig: Image.Image) -> str:
    """«borde» si la figura llega cortada abajo (de la cintura para arriba); si no, «piso»."""
    a = fig.convert("RGBA").getchannel("A")
    caja = a.point(lambda v: 255 if v > 8 else 0).getbbox()
    if not caja:
        return "piso"
    a = a.crop(caja)
    fila = a.crop((0, a.height - 4, a.width, a.height)).point(lambda v: 255 if v > 32 else 0)
    lleno = fila.histogram()[255] / (fila.width * fila.height)
    # cortada a la cintura: la última fila está llena; parada: solo los pies
    return "borde" if lleno > 0.40 else "piso"


def ubicar(
    fig: Image.Image, p: Plantilla, apoyo_: str, arte: Arte
) -> tuple[Image.Image, tuple[int, int]]:
    ancho_c, alto_c = arte.lienzo.ancho, arte.lienzo.alto
    escala = p.alto * alto_c / fig.height
    f = fig.resize(
        (max(1, round(fig.width * escala)), max(1, round(fig.height * escala))),
        Image.Resampling.LANCZOS,
    )
    x = round(p.cx * ancho_c - f.width / 2)
    if p.recorte < 1 or apoyo_ == "borde":
        y = alto_c - f.height + (round(0.04 * alto_c) if p.recorte < 1 else 0)
    elif p.alto < 0.7:
        y = round(0.86 * alto_c - f.height)
    else:
        y = round(0.98 * alto_c - f.height)
    return f, (x, y)


def alfa_en_cuadro(f: Image.Image, pos: tuple[int, int], arte: Arte) -> Image.Image:
    a = Image.new("L", (arte.lienzo.ancho, arte.lienzo.alto), 0)
    a.paste(f.getchannel("A"), pos)
    return a


def componer(
    fondo: Image.Image, f: Image.Image, pos, apoyo_: str, p: Plantilla, arte: Arte
) -> Image.Image:
    ancho_c, alto_c = arte.lienzo.ancho, arte.lienzo.alto
    comp = fondo.copy()
    if apoyo_ == "piso" and p.recorte == 1:
        x, y = pos
        sombra = Image.new("L", (ancho_c, alto_c), 0)
        cx, y1 = x + f.width / 2, y + f.height
        ImageDraw.Draw(sombra).ellipse(
            (cx - 0.5 * f.width, y1 - 0.03 * alto_c, cx + 0.55 * f.width, y1 + 0.02 * alto_c),
            fill=190,
        )
        comp = Image.composite(
            Image.new("RGB", (ancho_c, alto_c)),
            comp,
            sombra.filter(ImageFilter.GaussianBlur(0.012 * alto_c)),
        )
    comp.paste(f, pos, f)
    return comp


def espejo_conviene(alfa: Image.Image, importante: Image.Image | None) -> bool:
    """C3: si la figura taparía lo importante del escenario, espejarlo."""
    if importante is None:
        return False
    imp = importante.convert("L").resize(alfa.size).point(lambda v: 255 if v > 128 else 0)
    return cuanto(alfa, ImageOps.mirror(imp)) < cuanto(alfa, imp)


# ── el fundido (E4 ronda 2) ───────────────────────────────────────────────────────
def mascara_fundir(alfa: Image.Image, arte: Arte) -> Image.Image:
    return dilatar(
        alfa.point(lambda v: 255 if v > 32 else 0),
        round(arte.fundido.dilatacion * arte.lienzo.alto),
    )


def zona(m: Image.Image, arte: Arte) -> tuple[int, int, int, int]:
    ancho_c, alto_c = arte.lienzo.ancho, arte.lienzo.alto
    x0, y0, x1, y1 = m.getbbox() or (0, 0, ancho_c, alto_c)
    mg = round(arte.fundido.margen * alto_c)
    return max(0, x0 - mg), max(0, y0 - mg), min(ancho_c, x1 + mg), min(alto_c, y1 + mg)


def igualar(editado: Image.Image, original: Image.Image, ref: Image.Image) -> Image.Image:
    """Media y desvío de cada canal de `editado` a los de `original`, medidos en `ref`."""
    if not ref.getbbox():
        return editado
    se, so = ImageStat.Stat(editado, ref), ImageStat.Stat(original, ref)
    tablas: list[int] = []
    for c in range(3):
        ke = so.stddev[c] / max(se.stddev[c], 1)
        tablas += [max(0, min(255, round((v - se.mean[c]) * ke + so.mean[c]))) for v in range(256)]
    return editado.point(tablas)


# ── el color (C5, C5b, C5c) ───────────────────────────────────────────────────────
def saturacion(im: Image.Image) -> float:
    _, s, v = im.convert("HSV").split()
    m = v.point(lambda x: 255 if x > 40 else 0)
    return ImageStat.Stat(s, m).mean[0] if m.getbbox() else 0.0


def acentos(im: Image.Image) -> Image.Image:
    """Las luces cálidas reales (llama, calabaza encendida): rojo-naranja, saturado y brillante.
    T6.4: también el amarillo muy brillante (ojos que brillan)."""
    return ImageChops.lighter(_calidos(im, 0, 32, 80), _calidos(im, 33, 45, 150)).filter(
        ImageFilter.GaussianBlur(2)
    )


def _calidos(im: Image.Image, h0: int, h1: int, brillo: int) -> Image.Image:
    h, s, v = im.convert("HSV").split()
    tono = h.point(lambda x: 255 if (h0 <= x <= h1 or (h0 == 0 and x >= 240)) else 0)
    m = ImageChops.multiply(tono, s.point(lambda x: 255 if x > 90 else 0))
    return ImageChops.multiply(m, v.point(lambda x: 255 if x > brillo else 0))


def desaturar(im: Image.Image, tope: float) -> Image.Image:
    m = acentos(im)
    h, s, v = im.convert("HSV").split()
    ref = ImageChops.multiply(
        ImageChops.invert(m).point(lambda x: 255 if x > 128 else 0),
        v.point(lambda x: 255 if x > 40 else 0),
    )
    sat = ImageStat.Stat(s, ref).mean[0] if ref.getbbox() else 0
    k = min(1.0, tope / sat) if sat else 1.0
    bajo = Image.merge("HSV", (h, s.point(lambda x: round(x * k)), v)).convert("RGB")
    return Image.composite(im, bajo, m)


def entonar(im: Image.Image, colores, fuerza: float) -> Image.Image:
    sombras, medios, luces = (tuple(c) for c in colores)
    gris = ImageOps.grayscale(im)
    tenida = ImageOps.colorize(gris, black=sombras, mid=medios, white=luces)
    out = Image.blend(gris.convert("RGB"), tenida, fuerza)
    return Image.composite(im.convert("RGB"), out, acentos(im))


def luz_calida(im: Image.Image, alfa: Image.Image, colores, fuerza: float) -> Image.Image:
    """Halloween (Spec-860 D2): todo gris; el naranja sale de la luz que hay en la figura (la
    calabaza) y de lo que ella alumbra."""
    alfa = alfa.convert("L").resize(im.size)
    gris = ImageOps.grayscale(im)
    sombras, medios, luces = (tuple(c) for c in colores)
    tibio = ImageOps.colorize(gris, black=sombras, mid=medios, white=luces)
    ac = ImageChops.multiply(acentos(im), alfa.point(lambda v: 255 if v > 128 else 0))
    cerca = dilatar(ac.point(lambda v: 255 if v > 64 else 0), 12)
    cerca = cerca.filter(ImageFilter.GaussianBlur(60))
    cerca = ImageChops.multiply(cerca, alfa).point(lambda v: round(v * fuerza))
    return Image.composite(
        im.convert("RGB"), Image.composite(tibio, gris.convert("RGB"), cerca), ac
    )


def colorear(im: Image.Image, alfa: Image.Image, color: str, tono: str, arte: Arte) -> Image.Image:
    """D23 + D25: blanco y negro, o desaturado con el tono del lugar (o Halloween)."""
    if color == "byn":
        return ImageOps.grayscale(im).convert("RGB")
    t = arte.tonos[tono]
    if t.figura:
        return luz_calida(im, alfa, t.colores, t.fuerza)
    return entonar(desaturar(im, arte.color.tope_desaturado), t.colores, t.fuerza)


# ── Spec-820: la luz de Yael, antes y después de la foto única ──────────────────────
def iluminar_fondo(fondo: Image.Image, arte: Arte) -> Image.Image:
    """S0: lo que ya es claro y difuso (lo lejano, la niebla) se vuelve niebla blanca; lo demás
    (troncos y plantas cercanos) queda oscuro, en silueta. Abajo (lo cercano) entra menos niebla."""
    n = arte.luz.niebla
    lum_ = ImageOps.autocontrast(fondo.convert("L"), cutoff=1)
    w, h = lum_.size
    abajo = Image.linear_gradient("L").resize((w, h))
    vert = abajo.point(
        lambda v: round(255 * max(n.piso_abajo, min(1.0, 1.25 - (v / 255) ** 2 * 1.3)))
    )
    lejos = lum_.filter(ImageFilter.GaussianBlur(n.difuminado)).point(
        lambda v: round(255 * min(1.0, max(0.0, (v - n.desde) / n.rango)))
    )
    m = ImageChops.multiply(vert, lejos).point(lambda v: round(v * n.fuerza))
    oscuro = lum_.point(lambda v: round(v * n.oscuro))
    return Image.composite(Image.new("L", (w, h), n.gris), oscuro, m).convert("RGB")


def ojos(figura_rgb: Image.Image, alfa: Image.Image, arte: Arte) -> Image.Image:
    """Los ojos que brillan (lo cálido, saturado y muy claro dentro de la figura). Solo por
    brillo marcaba en amarillo lo que el flash aclara en la foto del personaje."""
    claro = ImageOps.grayscale(figura_rgb).point(lambda v: 255 if v > arte.luz.ojos_umbral else 0)
    calido = ImageChops.multiply(acentos(figura_rgb).point(lambda v: 255 if v > 64 else 0), claro)
    return ImageChops.multiply(calido, alfa.point(lambda v: 255 if v > 128 else 0))


def silueta(figura_rgb: Image.Image, arte: Arte) -> Image.Image:
    """La figura casi negra: el contraluz de Yael (D5)."""
    t, k = arte.luz.silueta_techo, arte.luz.silueta_factor
    return figura_rgb.convert("L").point(lambda v: min(t, round(v * k))).convert("RGB")


def con_halo(comp: Image.Image, alfa: Image.Image, ojos_m: Image.Image, arte: Arte) -> Image.Image:
    """D5: niebla clara justo detrás de la figura (la despega) y los ojos marcados."""
    hl, alto = arte.luz.halo, comp.height
    duro = alfa.point(lambda v: 255 if v > 128 else 0)
    halo = dilatar(duro, round(hl.radio * alto)).filter(
        ImageFilter.GaussianBlur(hl.difuminado * alto)
    )
    halo = ImageChops.subtract(halo, duro).point(lambda v: round(v * hl.fuerza))
    out = Image.composite(Image.new("RGB", comp.size, tuple(hl.color)), comp, halo)
    color_ojos = Image.new("RGB", comp.size, tuple(arte.luz.ojos_color))
    return Image.composite(
        color_ojos, out, dilatar(ojos_m, 2).filter(ImageFilter.GaussianBlur(1.5))
    )


def es_clara(figura: Image.Image, arte: Arte) -> bool:
    """Spec-860: la figura es clara (una máscara blanca, un vestido blanco)."""
    m = figura.getchannel("A").point(lambda v: 255 if v > 128 else 0)
    hist = figura.convert("RGB").convert("L").histogram(m)
    total, acum = sum(hist), 0
    for v, n in enumerate(hist):
        acum += n
        if total and acum >= total * 0.75:
            return v >= arte.luz.clara.desde
    return False


def componer_con_luz(
    fondo: Image.Image,
    f: Image.Image,
    pos: tuple[int, int],
    alfa: Image.Image,
    arte: Arte,
    clara: bool = False,
) -> Image.Image:
    """La composición de partida de la foto única: el fondo con niebla, la figura en silueta (o
    en penumbra, si es clara, con sus luces), el halo detrás y los ojos."""
    base = iluminar_fondo(fondo, arte)
    color = Image.new("RGB", base.size)
    color.paste(f.convert("RGB"), pos)
    fig = silueta(color, arte)
    if clara:
        k = arte.luz.clara.factor
        fig = color.convert("L").point(lambda v: round(v * k)).convert("RGB")
        fig = Image.composite(color, fig, acentos(color))
    comp = Image.composite(fig, base, alfa.filter(ImageFilter.GaussianBlur(1.5)))
    return con_halo(comp, alfa, ojos(color, alfa, arte), arte)


def mascara_tronco(alfa: Image.Image, arte: Arte) -> Image.Image | None:
    """S1c: un tronco vertical, de arriba a abajo del cuadro, que tapa parte del cuerpo (la cabeza
    y un brazo quedan a la vista). En proporción a la caja de la figura."""
    caja = alfa.point(lambda v: 255 if v > 128 else 0).getbbox()
    if caja is None:
        return None
    t, (w, h) = arte.luz.tronco, alfa.size
    x0, _, x1, _ = caja
    cx, ancho = x0 + t.centro * (x1 - x0), t.ancho * (x1 - x0) / 2
    abajo = ancho * t.abajo
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).polygon(
        [(cx - ancho, 0), (cx + ancho, 0), (cx + abajo * 1.02, h), (cx - abajo * 1.1, h)], fill=255
    )
    return m.filter(ImageFilter.GaussianBlur(2))


def pegar_tronco(comp: Image.Image, tronco: Image.Image, semilla: int, arte: Arte) -> Image.Image:
    """La corteza: vetas verticales gruesas y oscuras con grietas (la textura real la pone la
    foto). Con un ruido fino, Z-Image lo leía como un poste liso (tanda 15)."""
    lo, hi = arte.luz.tronco.oscuro
    w, h = comp.size
    vetas = Image.effect_noise((max(1, w // 14), max(1, h // 40)), 90 + semilla % 16)
    vetas = ImageOps.autocontrast(vetas.resize((w, h), Image.Resampling.BICUBIC))
    grietas = Image.effect_noise((max(1, w // 4), max(1, h // 6)), 120).resize(
        (w, h), Image.Resampling.NEAREST
    )
    corteza = ImageChops.darker(vetas, grietas.point(lambda v: 255 if v > 60 else 0))
    corteza = corteza.point(lambda v: round(lo + (hi - lo) * v / 255)).convert("RGB")
    return Image.composite(corteza, comp, tronco)


def profundidad(
    comp: Image.Image, alfa: Image.Image, arte: Arte, tronco: Image.Image | None = None
) -> Image.Image:
    """La guía de la foto única (S1): una profundidad falsa. Lo oscuro es cerca y lo claro (la
    niebla) lejos; la figura, cerca; el halo, lejos (el corte que la despega, D5); el tronco, lo
    más cercano. Los bordes como guía fallaban: la corteza corría la figura (tanda 10)."""
    luz, alto = arte.luz, comp.height
    duro = alfa.point(lambda v: 255 if v > 128 else 0)
    lejos = ImageOps.invert(ImageOps.grayscale(comp).filter(ImageFilter.GaussianBlur(6)))
    g = luz.profundidad_gamma
    lejos = ImageOps.autocontrast(lejos, cutoff=1).point(lambda v: round(255 * (v / 255) ** g))
    anillo_ = dilatar(duro, round(luz.profundidad_anillo * alto)).filter(
        ImageFilter.GaussianBlur(0.03 * alto)
    )
    lejos = Image.composite(Image.new("L", comp.size, 0), lejos, anillo_)
    cerca = Image.composite(
        Image.new("L", comp.size, 225 if tronco is not None else 255),
        lejos,
        alfa.filter(ImageFilter.GaussianBlur(2)),
    )
    if tronco is not None:
        cerca = Image.composite(Image.new("L", comp.size, 255), cerca, tronco)
    return cerca.convert("RGB")


# ── Spec-860: siempre de noche y con niebla ───────────────────────────────────────────
def brillo(im: Image.Image) -> float:
    return ImageStat.Stat(im.convert("L")).mean[0]


def controlar_luz(foto: Image.Image, arte: Arte) -> Image.Image:
    """Después de la foto: si quedó tan oscura que no se entiende se multiplica (los negros siguen
    negros); si quedó clara se oscurece con una curva, sin tocar las luces cálidas."""
    n = arte.luz.noche
    im = lienzo(foto, arte)
    k, out = 1.0, im
    while brillo(out) < n.piso and k < n.ganancia_max:
        k += 0.05
        out = im.point(lambda v, k=k: min(255, round(v * k)))
    if brillo(out) <= n.techo:
        return out
    ac, g, clara = acentos(out), 1.0, out
    while brillo(out) > n.techo and g < n.gamma_max:
        g += 0.1
        out = Image.composite(clara, clara.point(lambda v, g=g: round(255 * (v / 255) ** g)), ac)
    return out


def _ruido(tam: tuple[int, int], celda: int, semilla: int, estira: float) -> Image.Image:
    r = random.Random(semilla)
    w, h = max(3, round(tam[0] / celda / estira)), max(3, round(tam[1] / celda))
    im = Image.frombytes("L", (w, h), bytes(r.randrange(256) for _ in range(w * h)))
    return im.resize(tam, Image.Resampling.BICUBIC)


def _jirones(tam: tuple[int, int], semilla: int, estira: float, celdas, corte: int) -> Image.Image:
    out = Image.new("L", tam)
    for celda, peso in zip(celdas, (0.5, 0.28, 0.14, 0.08), strict=True):
        o = _ruido(tam, celda, semilla + celda, estira)
        out = ImageChops.add(out, o.point(lambda v, p=peso: round(v * p)))
    return out.point(lambda v: min(255, max(0, round((v - corte) * 2.6))))


def bancos_de_niebla(tam: tuple[int, int], semilla: int) -> Image.Image:
    """Exterior: bancos bajos y anchos, densos abajo y en jirones arriba (máscara)."""
    n = _jirones(tam, semilla, 2.6, (170, 85, 40, 18), 95)
    vert = Image.linear_gradient("L").resize(tam)
    peso = vert.point(lambda v: round(255 * min(1, 0.16 + max(0, v / 255 - 0.38) * 1.5)))
    piso = vert.point(lambda v: round(255 * max(0, v / 255 - 0.68) * 0.9))
    bajos = ImageChops.multiply(n.point(lambda v: 90 + v // 2), piso)
    m = ImageChops.lighter(ImageChops.multiply(n, peso), bajos)
    return m.filter(ImageFilter.GaussianBlur(4))


def contar_figuras(mascara: Image.Image) -> int:
    """Cuántas figuras grandes separadas hay (tanda 2 del monte: Qwen dibujó dos criaturas)."""
    m = mascara.convert("L").resize((160, 90)).point(lambda v: 255 if v > 128 else 0)
    tam = sorted((len(g) for g in _manchas(m)), reverse=True)
    return sum(t >= tam[0] * 0.25 for t in tam) if tam else 0


def ajustar_ventana(im: Image.Image, caja: list[int], arte: Arte) -> list[int]:
    """La IA a veces marca la ventana con las cortinas y medio cuarto: de una caja ancha queda la
    franja más clara (de noche, la ventana es lo más claro de ese lado)."""
    tope = arte.luz.bancos.ventana_ancho
    if not caja or caja[2] - caja[0] <= tope:
        return caja
    g = im.convert("L").filter(ImageFilter.GaussianBlur(8))
    y0, y1 = (round(caja[k] / 1000 * g.height) for k in (1, 3))

    def claro(x: int) -> float:
        a, b = (round(v / 1000 * g.width) for v in (x, x + tope))
        return ImageStat.Stat(g.crop((a, y0, b, max(y0 + 1, y1)))).median[0]

    x = max(range(caja[0], caja[2] - tope + 1, 20), key=claro)
    return [x, caja[1], x + tope, caja[3]]


def niebla_de_ventana(tam: tuple[int, int], caja: list[int] | None, semilla: int) -> Image.Image:
    """Interior: sale de la ventana (`caja`, de 0 a 1000), cae por el alféizar y se pierde en el
    piso. Sin caja, solo una capa tenue al ras del piso (máscara)."""
    w, h = tam
    d = Image.new("L", tam)
    p = ImageDraw.Draw(d)
    if caja:
        x0, _, x1, y1 = (round(c / 1000 * t) for c, t in zip(caja, (w, h, w, h), strict=True))
        y0, ancho = round(caja[1] / 1000 * h), max(1, x1 - x0)
        lado = 1 if x0 + x1 < w else -1  # hacia el lado del cuarto
        cerca, lejos = (x0, x1) if lado > 0 else (x1, x0)
        p.rectangle((x0, y0, x1, y1), fill=150)  # afuera: se ve por el vidrio
        p.polygon(
            [
                (cerca, y1 - 0.1 * h),
                (lejos + lado * 0.12 * ancho, y1 - 0.18 * h),
                (lejos + lado * 0.8 * ancho, h),
                (cerca - lado * 0.3 * ancho, h),
            ],
            fill=235,
        )
        piso = Image.new("L", tam)
        q = ImageDraw.Draw(piso)
        for x in range(w):
            fuera = max(0, (x - lejos) * lado) if (x - cerca) * lado >= 0 else None
            if fuera is not None:
                v = max(0.0, 1 - fuera / (2.4 * ancho))
                q.line((x, round(h * 0.80), x, h), fill=round(190 * v))
        d = ImageChops.lighter(d, piso)
    else:
        p.rectangle((0, round(h * 0.88), w, h), fill=150)
    d = d.filter(ImageFilter.GaussianBlur(45))
    t = _jirones(tam, semilla, 1.9, (150, 75, 36, 16), 85).point(lambda v: 60 + round(v * 0.76))
    return ImageChops.multiply(d, t)


def poner_niebla(
    im: Image.Image,
    figura: Image.Image,
    semilla: int,
    arte: Arte,
    interior: bool = False,
    ventana: list[int] | None = None,
) -> Image.Image:
    """D5: la niebla detrás de la figura; delante, solo al pie (o un velo, en un interior). Las
    luces cálidas quedan."""
    b, tam = arte.luz.bancos, im.size
    fig = figura.convert("L").resize(tam)
    if interior:
        duro = fig.point(lambda v: 255 if v > 128 else 0).filter(ImageFilter.GaussianBlur(2))
        m = niebla_de_ventana(tam, ventana, semilla)
        delante = ImageChops.multiply(m, duro).point(lambda v: round(v * b.velo))
    else:
        duro = fig.filter(ImageFilter.GaussianBlur(2))
        m = bancos_de_niebla(tam, semilla)
        pie = Image.linear_gradient("L").resize(tam)
        pie = pie.point(lambda v: round(255 * max(0, v / 255 - 0.72) * 2.4))
        delante = ImageChops.multiply(bancos_de_niebla(tam, semilla + 500), pie)
        delante = ImageChops.multiply(delante, duro)
    m = ImageChops.lighter(ImageChops.multiply(m, ImageOps.invert(duro)), delante)
    m = ImageChops.subtract(m, acentos(im)).point(lambda v: round(v * b.fuerza))
    return Image.composite(Image.new("RGB", tam, tuple(b.color)), im.convert("RGB"), m)


def despegar(foto: Image.Image, figura: Image.Image, arte: Arte) -> Image.Image:
    """D5: un anillo de niebla apenas más clara alrededor de la figura (no sobre ella)."""
    d, alto = arte.luz.despegar, foto.height
    m = figura.convert("L").resize(foto.size).point(lambda v: 255 if v > 128 else 0)
    anillo_ = ImageChops.subtract(
        dilatar(m, round(d.anillo * alto)).filter(ImageFilter.GaussianBlur(d.difuminado * alto)), m
    )
    claro = ImageChops.screen(foto, Image.new("RGB", foto.size, tuple(d.color)))
    return Image.composite(claro, foto, anillo_.point(lambda v: round(v * d.fuerza)))


def mate(foto: Image.Image, figura: Image.Image, arte: Arte) -> Image.Image:
    """D7: dentro de la figura las luces se aplastan (sin brillo húmedo ni de plástico). Los ojos
    (lo cálido y muy claro) y el borde (la luz de contorno) quedan."""
    mt, alto = arte.luz.mate, foto.height
    m = figura.convert("L").resize(foto.size).point(lambda v: 255 if v > 128 else 0)
    nucleo = erosionar(m, max(1, round(mt.nucleo * alto))).filter(ImageFilter.GaussianBlur(3))
    nucleo = ImageChops.subtract(
        nucleo, dilatar(acentos(foto), 3).filter(ImageFilter.GaussianBlur(2))
    )
    t, k = mt.techo, mt.compresion
    aplastada = foto.point(lambda v: v if v < t else round(t + (v - t) * k))
    return Image.composite(aplastada, foto, nucleo)


def devolver_ojos(
    final: Image.Image,
    comp: Image.Image,
    figura: Image.Image,
    arte: Arte,
    color: list[int] | None = None,
) -> Image.Image:
    """Si la foto apagó los ojos (ninguna luz cálida dentro de la figura, tanda 15), vuelve el
    brillo de la composición, solo donde la cabeza sigue estando (dentro de la figura de la foto)."""
    m = figura.convert("L").resize(final.size).point(lambda v: 255 if v > 128 else 0)
    if ImageChops.multiply(acentos(final), m).point(lambda v: 255 if v > 64 else 0).getbbox():
        return final
    ojos_comp = acentos(comp.resize(final.size)).point(lambda v: 255 if v > 64 else 0)
    ojos_comp = ImageChops.multiply(ojos_comp, m)
    if ojos_comp.getbbox() is None:
        return final
    brillo = Image.new("RGB", final.size, tuple(color or arte.luz.ojos_color))
    halo = dilatar(ojos_comp, 3).filter(ImageFilter.GaussianBlur(3))
    return Image.composite(ImageChops.screen(final, brillo), final, halo)


# ── Spec-840 D14 y D15: los ojos rojos y las manchas naranjas ─────────────────────────
def _manchas(m: Image.Image) -> list[list[tuple[int, int]]]:
    """Los grupos de pixeles encendidos que se tocan."""
    px, (w, h) = m.load(), m.size
    vistos: set[tuple[int, int]] = set()
    out = []
    for y in range(h):
        for x in range(w):
            if not px[x, y] or (x, y) in vistos:
                continue
            pila, grupo = [(x, y)], []
            vistos.add((x, y))
            while pila:
                cx, cy = pila.pop()
                grupo.append((cx, cy))
                for n in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= n[0] < w and 0 <= n[1] < h and px[n] and n not in vistos:
                        vistos.add(n)
                        pila.append(n)
            out.append(grupo)
    return out


def _centro(grupo: list[tuple[int, int]]) -> tuple[float, float]:
    return sum(p[0] for p in grupo) / len(grupo), sum(p[1] for p in grupo) / len(grupo)


def _rojo(foto: Image.Image) -> Image.Image:
    r, g, b = foto.split()
    return ImageChops.subtract(r, ImageChops.lighter(g, b))


def figura_o_composicion(figura: Image.Image, alfa: Image.Image, arte: Arte) -> Image.Image:
    """D17: si el recorte de la foto casi no coincide con donde va la figura, recortó otra cosa:
    vale la figura de la composición."""
    ref = alfa.convert("L").resize(figura.size)
    duro = ref.point(lambda v: 255 if v > 128 else 0)
    comun = ImageChops.multiply(duro, figura.point(lambda v: 255 if v > 128 else 0))
    total = duro.histogram()[255]
    if total and comun.histogram()[255] / total < arte.retoque.recorte_minimo:
        return ref
    return figura


def ojos_rojos(
    foto: Image.Image, comp: Image.Image, figura: Image.Image, arte: Arte
) -> list[tuple[float, float]]:
    """D14: dónde quedaron los ojos rojos en la foto (dos como mucho). Cerca de los ojos de la
    composición; si ella no los tiene, solo lo muy rojo. Si no hay ninguno, no se inventa."""
    c = arte.retoque.ojos_rojos
    dentro = dilatar(figura.point(lambda v: 255 if v > 100 else 0), 3)
    cerca = [_centro(m) for m in _manchas(acentos(comp).point(lambda v: 255 if v > 64 else 0))]
    rojo = _rojo(foto)
    px = rojo.load()
    hallados = []
    for m in _manchas(
        ImageChops.multiply(rojo.point(lambda v: 255 if v > c.exceso else 0), dentro)
    ):
        x, y = _centro(m)
        pico = max(px[p] for p in m)
        # cerca de los ojos de la composición, o muy rojo (la foto mueve la cabeza)
        fuerte = pico > c.pico or any((x - a) ** 2 + (y - b) ** 2 < c.cerca**2 for a, b in cerca)
        if 3 <= len(m) <= c.mancha_max:
            hallados.append((pico, fuerte, (x, y), len(m)))
    hallados.sort(reverse=True)
    # primero un par: dos manchas a distancia de ojos, casi a la misma altura y parecidas
    pares = [
        (pa + pb - 2 * abs(a[1] - b[1]) - 40 * abs(na - nb) / max(na, nb), a, b)
        for k, (pa, fa, a, na) in enumerate(hallados)
        for pb, _, b, nb in hallados[k + 1 :]
        if fa
        and c.separacion[0] < abs(a[0] - b[0]) < c.separacion[1]
        and abs(a[1] - b[1]) < c.desnivel
        and pb > pa * c.parecido
    ]
    out: list[tuple[float, float]] = []
    if pares:
        out = list(max(pares)[1:])
    else:
        out = [h[2] for h in hallados if h[1] and h[3] <= c.solo_max][:1]
    return out


def _redondeles(tam: tuple[int, int], centros, rx: float, ry: float) -> Image.Image:
    m = Image.new("L", tam, 0)
    d = ImageDraw.Draw(m)
    for x, y in centros:
        d.ellipse((x - rx, y - ry, x + rx, y + ry), fill=255)
    return m


def encender_ojos(final: Image.Image, foto: Image.Image, centros, arte: Arte) -> Image.Image:
    """D14: el ojo se copia de la foto, con su forma, sobre la imagen ya coloreada."""
    c = arte.retoque.ojos_rojos
    m = _redondeles(final.size, centros, c.radio, c.radio * 0.8)
    rojo = _rojo(foto).point(lambda v: min(255, int(v * c.ganancia)))
    luz = Image.merge("RGB", (rojo, rojo.point(lambda v: v // 9), rojo.point(lambda v: v // 11)))
    brillo = luz.filter(ImageFilter.GaussianBlur(4)).point(lambda v: int(v * 0.9))
    encendida = ImageChops.screen(ImageChops.screen(final, luz), brillo)
    return Image.composite(encendida, final, m.filter(ImageFilter.GaussianBlur(3)))


def sin_manchas(im: Image.Image, centros) -> Image.Image:
    """D15: lo cálido lejos de los ojos pasa a gris antes del color, y toma el tono del lugar."""
    lejos = ImageOps.invert(_redondeles(im.size, centros, 12, 12))
    m = ImageChops.multiply(acentos(im), lejos).point(lambda v: 255 if v > 8 else 0)
    m = ImageChops.multiply(dilatar(m, 6), lejos).filter(ImageFilter.GaussianBlur(4))
    return Image.composite(ImageOps.grayscale(im).convert("RGB"), im, m)


def colorear_en_su_lugar(
    sin_color: Image.Image,
    figura: Image.Image,
    foto: Image.Image,
    comp: Image.Image,
    color: str,
    tono: str,
    ojos_en_rojo: bool,
    limpiar: bool,
    arte: Arte,
) -> Image.Image:
    """El color de las composiciones de la casilla. En blanco y negro y con Halloween, el de
    siempre. Solo cambian los ojos y las manchas: el resto queda igual."""
    out = colorear(sin_color, figura, color, tono, arte)
    if color == "byn" or arte.tonos[tono].figura:
        return out
    foto, comp = foto.convert("RGB").resize(out.size), comp.convert("RGB").resize(out.size)
    centros = ojos_rojos(foto, comp, figura.resize(out.size), arte) if ojos_en_rojo else []
    # con ojos rojos que no se encontraron, limpiar podría apagarlos
    if limpiar and (centros or not ojos_en_rojo):
        limpia = colorear(sin_manchas(sin_color, centros), figura, color, tono, arte)
        cambio = ImageChops.difference(limpia, out).convert("L")
        cambio = dilatar(cambio.point(lambda v: 255 if v > 4 else 0), 4)
        out = Image.composite(limpia, out, cambio.filter(ImageFilter.GaussianBlur(3)))
    return encender_ojos(out, foto, centros, arte) if centros else out


def contar_ojos(im: Image.Image, lado: int = 320, minimo: int = 2) -> int:
    """Cuántas luces cálidas sueltas hay (los ojos que brillan). 4 o más = una cabeza de más
    (tanda 18). Sobre una versión chica y por manchas conectadas, sin numpy."""
    chica = im.convert("RGB").copy()
    chica.thumbnail((lado, lado))
    m = acentos(chica).point(lambda v: 255 if v > 64 else 0)
    w, h = m.size
    px = m.load()
    vistos: set[tuple[int, int]] = set()
    manchas = 0
    for y in range(h):
        for x in range(w):
            if px[x, y] == 0 or (x, y) in vistos:
                continue
            pila, tam = [(x, y)], 0
            vistos.add((x, y))
            while pila:
                cx, cy = pila.pop()
                tam += 1
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < w and 0 <= ny < h and px[nx, ny] and (nx, ny) not in vistos:
                        vistos.add((nx, ny))
                        pila.append((nx, ny))
            if tam >= minimo:
                manchas += 1
    return manchas


def medir_luz(im: Image.Image) -> dict[str, int]:
    """La luz de una imagen (Spec-820 §1.1): media, p5 y p95 de la luminancia."""
    g = im.convert("L")
    hist, n = g.histogram(), g.width * g.height

    def pc(q: float) -> int:
        acum = 0
        for i, v in enumerate(hist):
            acum += v
            if acum >= n * q:
                return i
        return 255

    return {"media": round(ImageStat.Stat(g).mean[0]), "p5": pc(0.05), "p95": pc(0.95)}


# ── Spec-840: la composición de Yael (sus dos bocetos juntos) ──────────────────────
def figura_del_boceto(boceto: Image.Image, umbral: int = 40) -> Image.Image:
    """Lo dibujado en un boceto (L): lo que se aparta del color del fondo (la mediana del marco
    de 4 px) en más de `umbral`. Sirve con fondo gris, blanco o de cualquier color liso."""
    rgb = boceto.convert("RGB")
    w, h = rgb.size
    marco = Image.new("L", (w, h), 255)
    ImageDraw.Draw(marco).rectangle((4, 4, w - 5, h - 5), fill=0)
    fondo = tuple(round(v) for v in ImageStat.Stat(rgb, marco).median)
    dif = ImageChops.difference(rgb, Image.new("RGB", (w, h), fondo)).convert("L")
    return dif.point(lambda v: 255 if v > umbral else 0)


def _cerrar(m: Image.Image, radio: int) -> Image.Image:
    """Cierra los huecos entre trazos (el contorno dibujado → una mancha llena)."""
    return erosionar(dilatar(m, radio), radio)


def silueta_del_boceto(boceto: Image.Image, arte: Arte) -> Image.Image:
    """S0d: la silueta de la figura del boceto en el cuadro, un poco más ancha (el pelo)."""
    e = arte.en_su_lugar
    tam = (arte.lienzo.ancho, arte.lienzo.alto)
    m = _cerrar(figura_del_boceto(boceto, e.umbral).resize(tam), 4)
    return dilatar(m, max(1, round(e.ensanche * tam[1]))).filter(ImageFilter.GaussianBlur(4))


def en_su_lugar(
    figura: Image.Image, boceto: Image.Image, arte: Arte
) -> tuple[Image.Image, Image.Image]:
    """D1 + S0d: la pieza donde salió (Qwen ya respeta el lugar del boceto), con el mismo
    encuadre que el escenario, cortada con la silueta del boceto: lo que la pieza inventó (una
    pierna que ella no dibujó porque queda detrás de la pared) se va. → (figura RGBA, alfa)."""
    f = lienzo_rgba(figura, arte)
    alfa = ImageChops.multiply(f.getchannel("A"), silueta_del_boceto(boceto, arte))
    f.putalpha(alfa)
    return f, alfa


def guia_bocetos(boceto_fig: Image.Image, boceto_esc: Image.Image, arte: Arte) -> Image.Image:
    """S0c: la guía de la foto = sus dos bocetos juntos, como líneas blancas sobre negro: las del
    escenario sin lo que tapa la figura, más el contorno y las líneas de adentro de la figura.
    La guía de profundidad de la 820 (lo claro lejos) reacomodaba los interiores."""
    tam = (arte.lienzo.ancho, arte.lienzo.alto)
    esc = scribble(boceto_esc.convert("RGB").resize(tam)).convert("L")
    lleno = _cerrar(figura_del_boceto(boceto_fig, arte.en_su_lugar.umbral).resize(tam), 4)
    esc = ImageChops.subtract(esc, lleno)
    borde = ImageChops.subtract(dilatar(lleno, 2), lleno)
    internas = scribble(boceto_fig.convert("RGB").resize(tam)).convert("L")
    internas = ImageChops.multiply(ImageOps.invert(internas), lleno)
    internas = internas.point(lambda v: 255 if v > 140 else 0)
    return ImageChops.lighter(ImageChops.lighter(esc, borde), internas).convert("RGB")


def lineas_de_escena(escena: Image.Image, figura: Image.Image) -> Image.Image:
    """S2d: una escena de Qwen como boceto: sus líneas grandes (achicada y suavizada, sin las
    texturas, que la foto dibujaba como grabado) sin lo que tapa la figura, más su contorno."""
    w, h = escena.size
    cw, ch = max(8, w // 3), max(8, h // 3)
    chica = escena.convert("L").resize((cw, ch), Image.Resampling.LANCZOS)
    chica = ImageOps.autocontrast(chica, cutoff=1).filter(ImageFilter.GaussianBlur(1.6))
    b = ImageOps.autocontrast(chica.filter(ImageFilter.FIND_EDGES), cutoff=1)
    b = b.point(lambda v: 255 if v > 110 else 0).crop((2, 2, cw - 2, ch - 2)).resize((w, h))
    b = b.point(lambda v: 255 if v > 100 else 0)
    lleno = dilatar(figura.convert("L").resize((w, h)).point(lambda v: 255 if v > 128 else 0), 4)
    b = ImageChops.subtract(b, lleno)
    borde = ImageChops.subtract(dilatar(lleno, 2), lleno)
    return ImageChops.lighter(b, borde).convert("RGB")


def sobre_gris(figura: Image.Image, gris: int = 128) -> Image.Image:
    """La pieza con alfa sobre un fondo gris liso (la referencia de la criatura para Qwen)."""
    f = figura.convert("RGBA")
    plano = Image.new("RGBA", f.size, (gris, gris, gris, 255))
    plano.alpha_composite(f)
    return plano.convert("RGB")


def sin_calidos_afuera(im: Image.Image, figura: Image.Image) -> Image.Image:
    """S1/S2: las luces cálidas solo dentro de la figura (los ojos). Afuera (una lámpara, las que
    inventa la foto en la pared) pasan a gris, así el color no las respeta como acentos."""
    m = figura.convert("L").resize(im.size)
    afuera = ImageChops.multiply(acentos(im), ImageOps.invert(m))
    return Image.composite(ImageOps.grayscale(im).convert("RGB"), im, dilatar(afuera, 6))
