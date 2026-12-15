"""Spec-890: los dibujos de la autora antes de la foto (bocetos inventados, sin GPU ni IA)."""

from PIL import Image, ImageDraw

from src.application.services.miniatura import bocetos as b
from src.application.services.miniatura.arte import arte

TAM = (1280, 720)


def _figura(papel=(255, 255, 255), trazo=(10, 10, 10), ancho=6, hueco=False) -> Image.Image:
    """Una figura (un óvalo con cabeza) dibujada en el papel, con el trazo cerrado o con un
    hueco chico (lápiz)."""
    im = Image.new("RGB", TAM, papel)
    d = ImageDraw.Draw(im)
    d.ellipse((560, 260, 720, 640), outline=trazo, width=ancho)
    d.ellipse((600, 160, 680, 250), outline=trazo, width=ancho)
    d.line((640, 250, 640, 260), fill=trazo, width=ancho)
    if hueco:
        d.rectangle((557, 440, 568, 442), fill=papel)
    return im


def _lugar() -> Image.Image:
    im = Image.new("RGB", TAM, (240, 240, 240))
    ImageDraw.Draw(im).rectangle((0, 500, 1280, 720), fill=(120, 120, 120))
    return im


def _adentro(sil: Image.Image) -> bool:
    return sil.getpixel((640, 450)) > 200 and sil.getpixel((640, 200)) > 200


def test_silueta_en_papel_blanco_y_gris():
    for papel in ((255, 255, 255), (170, 170, 170)):
        sil = b.silueta(_figura(papel=papel), TAM)
        assert _adentro(sil), papel
        assert sil.getpixel((100, 100)) == 0 and sil.getpixel((1200, 700)) == 0


def test_silueta_a_lapiz_con_un_hueco_en_el_trazo():
    sil = b.silueta(_figura(trazo=(90, 90, 90), ancho=2, hueco=True), TAM)
    assert _adentro(sil)
    assert sil.getpixel((300, 450)) == 0


def test_lo_tapado_sale_del_storyboard_y_lo_demas_queda_igual():
    a = arte()
    fig, lugar = _figura(), _lugar()
    delante = Image.new("L", TAM, 0)
    ImageDraw.Draw(delante).rectangle((0, 450, 1280, 720), fill=255)  # la pared de abajo
    sb, visible = b.storyboard(fig, lugar, delante, None, a)
    assert visible.getpixel((640, 550)) == 0 and visible.getpixel((640, 350)) > 200
    assert sb.getpixel((640, 560)) == lugar.getpixel((640, 560))  # se ve el lugar, sin pintar nada
    entera = b.entera(fig, lugar, None, a)
    assert entera.getpixel((640, 560)) == (255, 255, 255)  # entera: la figura con su papel
    assert sb.getpixel((100, 100)) == lugar.getpixel((100, 100))


def test_sin_la_casilla_las_4_plantillas_dan_4_posiciones():
    a = arte()
    cajas = {nombre: b.figura(_figura(), p, a)[1].getbbox() for nombre, p in a.plantillas.items()}
    assert all(cajas.values())
    assert len(set(cajas.values())) == 4


def test_lamina_numerada_y_lo_que_tapa():
    sil = b.silueta(_figura(), TAM)
    m1, m2 = Image.new("L", TAM, 0), Image.new("L", TAM, 0)
    ImageDraw.Draw(m1).rectangle((0, 0, 400, 720), fill=255)
    ImageDraw.Draw(m2).rectangle((880, 0, 1280, 720), fill=255)
    lam = b.lamina(_lugar(), [m1, m2], sil)
    assert lam.size == TAM and lam.getpixel((200, 100)) != _lugar().getpixel((200, 100))
    d = b.delante([m1, m2], [2], TAM)
    assert d.getpixel((1000, 100)) == 255 and d.getpixel((200, 100)) == 0


def test_mayoria_de_los_votos():
    assert b.mayoria([[4, 5], [1, 2, 4, 5], [1, 2, 4, 5]], 8) == [1, 2, 4, 5]
    assert b.mayoria([[], [], [6]], 8) == []
    assert b.mayoria([[3], [3], [3]], 8) == [3]
    assert b.mayoria([[9], [9]], 8) == []  # un número que no existe
    assert b.mayoria([[1, 1], [], []], 8) == []  # repetir no cuenta dos veces
