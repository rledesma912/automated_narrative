"""Spec-970 D4: el mockup, la maqueta que el modelo de la foto respeta (Python puro).

Parte de su figura ya terminada, de su boceto del lugar y de la ficha que llenó la IA (`Ficha`):
- `suelta`: nada la tapa. Con la casilla, donde la dibujó; si no, del lado y del tamaño que dice.
- `abertura`: entra por una ventana, una puerta o una carpa. Se ve lo que pasa por el hueco y las
  partes que ya están adentro; lo demás queda del otro lado (o como sombra en la tela).
- `detras`: algo la tapa. El código prueba dónde y de qué tamaño ponerla para que se vea lo que
  pide la ficha; si ninguna ubicación sirve, va el muñeco del banco de poses, ya en esa pose.
"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from src.application.services.miniatura.arte import Arte, Pose
from src.domain.thumbnail import Ficha

CHICO = (320, 180)  # para probar ubicaciones
GRIS = (128, 128, 128)
# lo que se ve por un hueco: la noche, con un claro arriba (la luna), para que el cuerpo se recorte
AFUERA, CLARO = (38, 50, 62), (150, 172, 190)
_mas, _menos, _y = ImageChops.lighter, ImageChops.subtract, ImageChops.multiply


@dataclass
class Mascaras:
    """Lo que recortó SAM 3, en el cuadro (L): de la figura, la cabeza, lo que lleva (las astas),
    las manos y los brazos; del boceto del lugar, `tapa` y `libre`."""

    cabeza: Image.Image | None = None
    lleva: Image.Image | None = None
    manos: Image.Image | None = None
    brazos: Image.Image | None = None
    tapa: Image.Image | None = None
    libre: Image.Image | None = None


@dataclass
class Mockup:
    imagen: Image.Image  # la escena armada
    criatura: Image.Image  # lo que se ve de la figura, sobre gris: cómo es
    luz: Image.Image  # dónde queda la luz (L)
    camino: str  # "dibujo" | "muneco"
    aviso: str = ""  # clave de un mensaje de `miniatura.avisos`


def binaria(m: Image.Image, tam: tuple[int, int] | None = None) -> Image.Image:
    m = m.convert("L")
    return (m.resize(tam) if tam else m).point(lambda v: 255 if v > 127 else 0)


def _suave(m: Image.Image, r: float) -> Image.Image:
    return m.filter(ImageFilter.GaussianBlur(r))


def _crece(m: Image.Image, k: int) -> Image.Image:
    return m.filter(ImageFilter.MaxFilter(k))


def _achica(m: Image.Image, k: int) -> Image.Image:
    return m.filter(ImageFilter.MinFilter(k))


def _area(m: Image.Image) -> int:
    return m.histogram()[255]


def _centro(m: Image.Image) -> tuple[int, int] | None:
    c = m.getbbox()
    return ((c[0] + c[2]) // 2, (c[1] + c[3]) // 2) if c else None


def trozos(m: Image.Image, minimo: int, paso: int = 1) -> list[Image.Image]:
    """Las partes separadas de una máscara, de la más grande a la más chica."""
    m, out = m.copy(), []
    for y in range(0, m.height, paso):
        for x in range(0, m.width, paso):
            if m.getpixel((x, y)) == 255:
                ImageDraw.floodfill(m, (x, y), 128)
                z = m.point(lambda v: 255 if v == 128 else 0)
                m = m.point(lambda v: 0 if v == 128 else v)
                if _area(z) >= minimo:
                    out.append(z)
    return sorted(out, key=_area, reverse=True)


def aclarada(fig: Image.Image) -> Image.Image:
    """La figura, un poco más clara: el modelo copia lo que alcanza a leer."""
    return fig.convert("RGB").point(lambda v: round(255 * (v / 255) ** 0.62))


# ── el hueco ──────────────────────────────────────────────────────────────────────
def hueco(lugar: Image.Image, donde: tuple[int, int] | None) -> Image.Image | None:
    """La abertura del boceto del lugar: si en `donde` (la cabeza) es oscuro, la mancha oscura; si
    no, lo que encierran las líneas. Sin `donde`, la mancha oscura más grande. None si se escapa
    (las líneas no cierran) o es muy chica."""
    g = lugar.convert("L")
    oscuro = _crece(_achica(g.point(lambda v: 255 if v < 66 else 0), 9), 11)
    total = g.width * g.height
    manchas = [m for m in trozos(oscuro, round(total * 0.02), 40) if _area(m) < total * 0.6]
    if donde is None:
        return manchas[0] if manchas else None
    for m in manchas:
        if m.getpixel(donde):
            return m
    lineas = _crece(g.point(lambda v: 255 if v < 60 else 0), 5)
    if lineas.getpixel(donde):
        return None
    ImageDraw.floodfill(lineas, donde, 128)
    m = _crece(lineas.point(lambda v: 255 if v == 128 else 0), 7)
    return m if total * 0.02 < _area(m) < total * 0.6 else None


# ── las tres maneras ──────────────────────────────────────────────────────────────
def _armar(
    base: Image.Image, fig: Image.Image, visible: Image.Image, luz: Image.Image | None = None
) -> Mockup:
    gris = Image.new("RGB", base.size, GRIS)
    rgb = aclarada(fig)
    return Mockup(
        Image.composite(rgb, base, visible),
        Image.composite(rgb, gris, visible),
        luz or visible,
        "dibujo",
    )


def suelta(
    fig: Image.Image, lugar: Image.Image, f: Ficha, m: Mascaras, en_su_lugar: bool, arte: Arte
) -> Mockup:
    tam = lugar.size
    if not en_su_lugar:
        fig = _ubicada(fig, f, m, arte)
    al = fig.getchannel("A")
    luz = al
    if m.libre is not None:  # lo que tiene que quedar entero también se lee, a media luz
        lejos = _achica(_suave(m.libre, 12), 3).point(lambda v: v // 2)
        luz = _mas(al, lejos)
    return _armar(lugar.convert("RGB").resize(tam), fig, al, luz)


def _ubicada(fig: Image.Image, f: Ficha, m: Mascaras, arte: Arte) -> Image.Image:
    """La figura del tamaño y del lado que dice la ficha, al costado de lo que no hay que tapar."""
    ancho, alto = fig.size
    c = arte.mockup
    a = fig.getchannel("A").getbbox()
    if a is None:
        return fig
    e = c.altos[f.distancia] * alto / (a[3] - a[1])
    if f.distancia == "cerca":  # de cerca se corta abajo; nunca se achica
        e = max(e, 1.0)
    cuerpo = fig.crop(a).resize(
        (max(1, round((a[2] - a[0]) * e)), max(1, round((a[3] - a[1]) * e)))
    )
    x = c.lados[f.lado] * ancho
    if m.libre is not None and (caja := m.libre.getbbox()):
        der = f.lado != "izq"
        x = (caja[2] + ancho) / 2 if der else caja[0] / 2
        x = min(max(x, 0.2 * ancho), 0.8 * ancho)
    y = a[1] if e == 1.0 else max(round(alto * 0.03), alto - cuerpo.height)
    out = Image.new("RGBA", fig.size, (0, 0, 0, 0))
    out.paste(cuerpo, (round(x - cuerpo.width / 2), y))
    return out


def abertura(
    fig: Image.Image, lugar: Image.Image, f: Ficha, m: Mascaras, en_su_lugar: bool
) -> Mockup | None:
    """None si no se encuentra el hueco."""
    tam = lugar.size
    cabeza = m.cabeza and _centro(m.cabeza)
    if en_su_lugar:
        hu = hueco(lugar, cabeza) if cabeza else hueco(lugar, None)
    else:
        hu = hueco(lugar, m.tapa and _centro(m.tapa)) or hueco(lugar, None)
    if hu is None:
        return None
    vacia = Image.new("L", tam, 0)
    entra = _mas(_mas(m.cabeza or vacia, m.lleva or vacia), m.manos or vacia)
    brazos = m.brazos or vacia
    if not en_su_lugar and cabeza:  # la cabeza va al hueco
        cx, cy = _centro(hu)
        dx, dy = cx - cabeza[0], cy - cabeza[1]
        fig, entra, brazos = (_corrida(x, dx, dy) for x in (fig, entra, brazos))
    al = fig.getchannel("A")
    lado = _lado_del_cuerpo(al, hu)
    if f.sombra:  # del lado del cuerpo, el brazo quedó detrás de la tela; del otro, entró entero
        brazos = _menos(brazos, _menos(lado, hu))
        brazos = _mas(brazos, _y(binaria(al), ImageChops.invert(lado)))
    adentro = vacia
    for z in trozos(binaria(_y(_mas(entra, brazos), al)), tam[0] * tam[1] // 400, 4):
        adentro = _mas(adentro, z)  # sin las motas sueltas del recorte
    adentro = _crece(adentro, 5)
    base = lugar.convert("RGB").resize(tam)
    sombra = None
    if f.sombra:
        base, sombra = _tela_con_sombra(lugar, hu, al, adentro, lado)
    base = Image.composite(_la_noche(hu), base, _suave(hu, 1.5))
    visible = _y(_suave(_crece(_mas(hu, adentro), 3), 1.5), al)
    return _armar(base, fig, visible, _mas(visible, sombra) if sombra else visible)


def _la_noche(hu: Image.Image) -> Image.Image:
    x0, y0, x1, y1 = hu.getbbox()
    ancho, alto = x1 - x0, y1 - y0
    claro = Image.new("L", hu.size, 0)
    caja = (x1 - round(ancho * 0.8), y0 - alto // 4, x1 + ancho // 5, y0 + round(alto * 0.35))
    ImageDraw.Draw(claro).ellipse(caja, fill=255)
    noche = Image.new("RGB", hu.size, AFUERA)
    return Image.composite(Image.new("RGB", hu.size, CLARO), noche, _suave(claro, 70))


def _lado_del_cuerpo(al: Image.Image, hu: Image.Image) -> Image.Image:
    """La mitad del cuadro, a un lado del hueco, donde quedó casi todo el cuerpo."""
    ancho, alto = al.size
    x0, _, x1, _ = hu.getbbox()
    medio = round(x0 + (x1 - x0) * 0.45)
    afuera = binaria(_menos(al, hu))
    izq = _area(afuera.crop((0, 0, medio, alto)))
    der = _area(afuera.crop((medio, 0, ancho, alto)))
    lado = Image.new("L", al.size, 0)
    caja = (medio, 0, ancho, alto) if der >= izq else (0, 0, medio, alto)
    ImageDraw.Draw(lado).rectangle(caja, fill=255)
    return lado


def _corrida(im: Image.Image, dx: int, dy: int) -> Image.Image:
    out = Image.new(im.mode, im.size, 0)
    out.paste(im, (dx, dy))
    return out


def _tela_con_sombra(
    lugar: Image.Image,
    hu: Image.Image,
    al: Image.Image,
    adentro: Image.Image,
    lado: Image.Image,
) -> tuple[Image.Image, Image.Image]:
    """La tela cerrada, lisa cerca del hueco (sin la línea de la puerta, que el modelo abre) y
    clara del lado del cuerpo, con la sombra de lo que quedó afuera: con forma de cuerpo, no una
    mancha."""
    tam = lugar.size
    x0, _, x1, _ = hu.getbbox()
    lineas = lugar.convert("L").point(lambda v: 255 if v < 50 else 0)
    ImageDraw.Draw(lineas).rectangle((x0 - 30, 0, x1 + 90, tam[1]), fill=0)
    tela = Image.composite(
        Image.new("RGB", tam, (70, 76, 68)),
        Image.new("RGB", tam, (140, 148, 140)),
        _suave(lineas, 1.5),
    )
    tela = Image.composite(tela, tela.point(lambda v: round(v * 0.75)), _suave(lado, 60))
    cuerpo = binaria(_menos(_menos(al, _crece(adentro, 9)), hu))
    partes = trozos(cuerpo, 1, 8)
    sombra = partes[0] if partes else Image.new("L", tam, 0)
    tela = Image.composite(
        Image.new("RGB", tam, (30, 34, 34)),
        tela,
        _suave(_mas(sombra, _y(cuerpo, _crece(sombra, 25))), 7).point(lambda v: round(v * 0.78)),
    )
    borde = _suave(_menos(_crece(hu, 15), hu), 1)
    return Image.composite(Image.new("RGB", tam, (52, 56, 50)), tela, borde), _y(
        _suave(_crece(_achica(sombra.resize(CHICO), 3), 15), 6).resize(tam), lado
    )


def lugar_que_cumple(
    fig: Image.Image, f: Ficha, m: Mascaras, arte: Arte
) -> tuple[float, int] | None:
    """La escala y el corrimiento (en el cuadro) con los que su figura, detrás de lo que la tapa,
    muestra lo que pide la ficha: la cabeza entera, de su lado; las manos que dice y casi nada del
    resto. De las que sirven, la más parecida a como la dibujó. None si ninguna."""
    if m.cabeza is None or m.tapa is None:
        return None
    c = arte.mockup
    ancho, alto = CHICO
    al, cab = binaria(fig.getchannel("A"), CHICO), binaria(m.cabeza, CHICO)
    tapa = binaria(m.tapa, CHICO)
    manos = trozos(binaria(m.manos, CHICO), 40)[:2] if m.manos is not None else []
    caja = tapa.crop((0, alto // 3, ancho, alto)).getbbox()
    if caja is None or not _area(cab) or not _area(al):
        return None
    medio = (caja[0] + caja[2]) / 2
    mejor = None
    for e in (x / 10 for x in range(5, 17)):
        tam = round(ancho * e), round(alto * e)
        a, k, hs = (
            binaria(al, tam),
            binaria(cab, tam),
            [binaria(h, tam) for h in manos],
        )
        for dx in range(20 - tam[0], ancho - 20, 6):

            def puesta(x: Image.Image, dx: int = dx, y: int = alto - tam[1]) -> Image.Image:
                out = Image.new("L", CHICO, 0)
                out.paste(x, (dx, y))
                return out

            cabeza = puesta(k)
            centro = _centro(cabeza)
            if centro is None or _area(_menos(cabeza, tapa)) <= c.cabeza_a_la_vista * _area(k):
                continue
            if f.lado != "centro" and (centro[0] > medio) != (f.lado == "der"):
                continue
            puestas = [puesta(h) for h in hs]
            a_la_vista = [_area(_menos(p, tapa)) > c.mano_a_la_vista * _area(h) for p, h in zip(puestas, hs, strict=True)]  # fmt: skip
            if sum(a_la_vista) != min(f.manos, 2):
                continue
            resto = _menos(_menos(puesta(a), tapa), cabeza)
            for p in puestas:
                resto = _menos(resto, p)
            if _area(resto) >= c.cuerpo_a_la_vista * _area(a):
                continue
            lejos = abs(e - 1) + abs(dx + (tam[0] - ancho) / 2) / ancho
            if mejor is None or lejos < mejor[0]:
                mejor = (lejos, e, dx * 4)
    return mejor and mejor[1:]


def detras(
    fig: Image.Image,
    lugar: Image.Image,
    f: Ficha,
    m: Mascaras,
    en_su_lugar: bool,
    arte: Arte,
    pose: str = "",
) -> Mockup:
    """`pose`: lo que eligió ella («dibujo» o «muneco»); vacío, lo decide la regla."""
    tam = lugar.size
    base = lugar.convert("RGB")
    if m.tapa is None:  # no se encontró lo que la tapa: va entera y se avisa
        out = suelta(fig, lugar, f, m, en_su_lugar, arte)
        out.aviso = "no_encontre_lo_que_tapa"
        return out
    tapa = _suave(m.tapa, 1)
    donde = (1.0, 0) if en_su_lugar else lugar_que_cumple(fig, f, m, arte)
    banco = arte.poses.get("asomado") if f.tapa_vertical else None
    if banco and pose != "dibujo" and (donde is None or pose == "muneco"):
        return muneco(fig, base, m.tapa, f, banco)
    aviso = ""
    if donde is None:
        donde, aviso = _mejor_a_mano(f, m), "sin_pose"
    e, dx = donde
    w, h = round(tam[0] * e), round(tam[1] * e)
    puesta = Image.new("RGBA", tam, (0, 0, 0, 0))
    puesta.paste(fig.resize((w, h)), (dx, tam[1] - h))
    out = _armar(base, puesta, _menos(puesta.getchannel("A"), tapa))
    out.aviso = aviso
    return out


def _mejor_a_mano(f: Ficha, m: Mascaras) -> tuple[float, int]:
    """Sin una ubicación que cumpla: la cabeza justo al lado de lo que la tapa."""
    if m.cabeza is None:
        return 1.0, 0
    c, t = m.cabeza.getbbox(), m.tapa.getbbox()
    if c is None or t is None:
        return 1.0, 0
    return 1.0, (t[0] - c[2] if f.lado == "izq" else t[2] - c[0])


def muneco(fig: Image.Image, lugar: Image.Image, tapa: Image.Image, f: Ficha, pose: Pose) -> Mockup:
    """El muñeco del banco detrás de lo que la tapa: su boceto del lugar se encuadra para que eso
    quede donde el muñeco lo necesita. Asoma por la derecha; por la izquierda, todo en espejo."""
    if f.lado == "izq":
        out = muneco(fig, ImageOps.mirror(lugar), ImageOps.mirror(tapa), f.model_copy(update={"lado": "der"}), pose)  # fmt: skip
        return Mockup(ImageOps.mirror(out.imagen), out.criatura, ImageOps.mirror(out.luz), "muneco")
    tam = ancho, alto = lugar.size
    izq, der = _lados(binaria(tapa))
    borde, grueso = pose.borde * ancho, pose.grueso * ancho
    e = min(max((der - izq) / grueso, 0.3), 1.0)
    w, h = round(ancho * e), round(alto * e)
    x0 = round(der - borde * e)
    y0 = round((alto - h) * pose.altura)
    caja = (x0, y0, x0 + w, y0 + h)
    base = Image.new("RGB", tam, lugar.getpixel((2, 2)))
    base.paste(lugar.crop(caja).resize(tam, Image.Resampling.LANCZOS))
    macizo = _suave(_crece(binaria(tapa), 5).crop(caja).resize(tam), 3)
    base.paste(_y(base, Image.new("RGB", tam, tuple(pose.tinte))), (0, 0), macizo)
    capa = Image.new("RGBA", tam, (0, 0, 0, 0))
    m = Image.open(pose.ruta).convert("RGBA")
    m = m.resize((round(ancho * pose.escala), round(alto * pose.escala)), Image.Resampling.LANCZOS)
    capa.paste(m, (round(pose.x * ancho), round(pose.y * alto)))
    al = capa.getchannel("A")
    base.paste(capa.convert("RGB"), (0, 0), al)
    entera = Image.new("RGB", tam, GRIS)  # cómo es: su figura entera (la pose la da el muñeco)
    entera.paste(fig.convert("RGB"), (0, 0), fig.getchannel("A"))
    return Mockup(base, entera, al, "muneco")


def _lados(tapa: Image.Image) -> tuple[int, int]:
    """De dónde a dónde va lo que tapa: el tramo más ancho de cada fila, y de todas la mediana
    (así no cuentan las ramas)."""
    lados = []
    for y in range(tapa.height // 3, tapa.height, 12):
        fila = tapa.crop((0, y, tapa.width, y + 1)).tobytes()
        mejor = max(fila.replace(b"\x00", b" ").split(b" "), key=len, default=b"")
        if mejor:
            x = fila.find(mejor)
            lados.append((x, x + len(mejor)))
    if not lados:
        x0, _, x1, _ = tapa.getbbox() or (0, 0, tapa.width, 0)
        return x0, x1
    return sorted(a for a, _ in lados)[len(lados) // 2], sorted(b for _, b in lados)[
        len(lados) // 2
    ]


# ── el otro encuadre ──────────────────────────────────────────────────────────────
def mas_cerca(m: Mockup, foco: tuple[int, int], parte: float) -> Mockup:
    """Lo mismo, visto más de cerca: se recorta alrededor de la cabeza."""
    w, h = round(m.imagen.width * parte), round(m.imagen.height * parte)
    x = min(max(round(foco[0] - w / 2), 0), m.imagen.width - w)
    y = min(max(round(foco[1] - h * 0.42), 0), m.imagen.height - h)

    def corte(im: Image.Image) -> Image.Image:
        return im.crop((x, y, x + w, y + h)).resize(im.size, Image.Resampling.LANCZOS)

    criatura = m.criatura if m.camino == "muneco" else corte(m.criatura)
    return Mockup(corte(m.imagen), criatura, corte(m.luz), m.camino, m.aviso)


def armar(
    fig: Image.Image,
    lugar: Image.Image,
    f: Ficha,
    m: Mascaras,
    en_su_lugar: bool,
    arte: Arte,
    pose: str = "",
) -> list[Mockup]:
    """Los dos encuadres: como lo cuenta y más de cerca."""
    tam = (arte.lienzo.ancho, arte.lienzo.alto)
    fig, lugar = fig.convert("RGBA").resize(tam), lugar.convert("RGB").resize(tam)
    if f.como == "detras":
        uno = detras(fig, lugar, f, m, en_su_lugar, arte, pose)
    elif f.como == "abertura":
        uno = abertura(fig, lugar, f, m, en_su_lugar)
        if uno is None:
            uno = suelta(fig, lugar, f, m, en_su_lugar, arte)
            uno.aviso = "no_encontre_la_abertura"
    else:
        uno = suelta(fig, lugar, f, m, en_su_lugar, arte)
    caja = uno.luz.point(lambda v: 255 if v > 200 else 0).getbbox() or (0, 0, *tam)
    foco = ((caja[0] + caja[2]) // 2, caja[1] + (caja[3] - caja[1]) // 4)
    return [uno, mas_cerca(uno, foco, arte.mockup.parte)]
