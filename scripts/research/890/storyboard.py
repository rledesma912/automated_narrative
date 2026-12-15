"""Spec-890 §7: el storyboard = sus dos bocetos juntos (la figura donde la dibujó, sin interpretar)."""

from PIL import Image, ImageChops, ImageDraw, ImageFilter


def silueta(boceto_fig: Image.Image, tam: tuple[int, int], umbral: int = 235) -> Image.Image:
    """Todo lo dibujado del personaje (también lo claro de adentro, como el cráneo): lo que no es
    fondo, con los huecos rellenos (el fondo se llena desde los bordes)."""
    g = boceto_fig.convert("L").resize(tam)
    trazo = g.point(lambda v: 255 if v < umbral else 0).filter(ImageFilter.MaxFilter(5))
    fondo = trazo.copy()
    w, h = tam
    for xy in [
        (0, 0),
        (w - 1, 0),
        (0, h - 1),
        (w - 1, h - 1),
        (w // 2, 0),
        (0, h // 2),
        (w - 1, h // 2),
    ]:
        if fondo.getpixel(xy) == 0:
            ImageDraw.floodfill(fondo, xy, 128)
    lleno = fondo.point(lambda v: 0 if v == 128 else 255)
    return lleno.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1))


def storyboard(boceto_fig: Image.Image, boceto_esc: Image.Image, tam=(1280, 720)):
    m = silueta(boceto_fig, tam)
    sb = Image.composite(
        boceto_fig.convert("RGB").resize(tam), boceto_esc.convert("RGB").resize(tam), m
    )
    return sb, m


def abertura(boceto_esc: Image.Image, tam=(1280, 720), umbral: int = 60) -> Image.Image:
    """La parte abierta de la entrada: la zona oscura grande del boceto del lugar (sin las líneas
    finas del trazo, que también son oscuras)."""
    g = boceto_esc.convert("L").resize(tam)
    oscuro = g.point(lambda v: 255 if v < umbral else 0)
    return (
        oscuro.filter(ImageFilter.MinFilter(11))
        .filter(ImageFilter.MaxFilter(15))
        .filter(ImageFilter.GaussianBlur(2))
    )


def storyboard_tapado(boceto_fig, boceto_esc, tam=(1280, 720), sombra: float = 0.45):
    """El storyboard con la oclusión de Yael: la criatura se ve entera solo en la abertura; detrás de
    la tela cerrada queda como una sombra que se transparenta (oscurecida y desenfocada)."""
    m = silueta(boceto_fig, tam)
    ab = abertura(boceto_esc, tam)
    visible = ImageChops.multiply(m, ab)
    tapado = ImageChops.subtract(m, ab)
    esc = boceto_esc.convert("RGB").resize(tam)
    oscura = esc.point(lambda v: int(v * (1 - sombra)))
    con_sombra = Image.composite(oscura, esc, tapado.filter(ImageFilter.GaussianBlur(10)))
    sb = Image.composite(boceto_fig.convert("RGB").resize(tam), con_sombra, visible)
    return sb, visible, tapado


def storyboard_con(
    boceto_fig, boceto_esc, delante: Image.Image, tam=(1280, 720), sombra: float = 0.45
):
    """Spec-890 §9: como `storyboard_tapado`, pero lo que tapa viene dado (la máscara de lo que está
    delante de la criatura, que sale de su texto)."""
    m = silueta(boceto_fig, tam)
    tapado = ImageChops.multiply(m, delante.resize(tam))
    visible = ImageChops.subtract(m, tapado)
    esc = boceto_esc.convert("RGB").resize(tam)
    oscura = esc.point(lambda v: int(v * (1 - sombra)))
    con_sombra = Image.composite(oscura, esc, tapado.filter(ImageFilter.GaussianBlur(10)))
    return (
        Image.composite(boceto_fig.convert("RGB").resize(tam), con_sombra, visible),
        visible,
        tapado,
    )


def silueta_general(boceto_fig: Image.Image, tam=(1280, 720), tolerancia: int = 18) -> Image.Image:
    """Como `silueta`, para cualquier papel (blanco o gris): el fondo es lo que se llega desde los
    bordes con el color del borde; lo demás (trazo y lo que encierra) es la figura."""
    g = boceto_fig.convert("L").resize(tam)
    w, h = tam
    bordes = [
        (0, 0),
        (w - 1, 0),
        (0, h - 1),
        (w - 1, h - 1),
        (w // 2, 0),
        (0, h // 2),
        (w - 1, h // 2),
    ]
    papel = sorted(g.getpixel(p) for p in bordes)[len(bordes) // 2]
    trazo = g.point(lambda v: 255 if abs(v - papel) > tolerancia else 0).filter(
        ImageFilter.MaxFilter(5)
    )
    fondo = trazo.copy()
    for xy in bordes:
        if fondo.getpixel(xy) == 0:
            ImageDraw.floodfill(fondo, xy, 128)
    lleno = fondo.point(lambda v: 0 if v == 128 else 255)
    return lleno.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1))
