"""Spec-970 D4: el mockup (dibujos inventados, sin GPU ni IA)."""

from PIL import Image, ImageDraw

from src.application.services.miniatura import mockup as k
from src.application.services.miniatura.arte import arte
from src.domain.thumbnail import Ficha

TAM = (1280, 720)


def _mascara(*cajas) -> Image.Image:
    m = Image.new("L", TAM, 0)
    for c in cajas:
        ImageDraw.Draw(m).rectangle(c, fill=255)
    return m


CABEZA, CUERPO = (600, 40, 720, 180), (560, 180, 760, 700)
MANOS = ((480, 400, 550, 470), (770, 400, 840, 470))


def _figura() -> Image.Image:
    im = Image.new("RGBA", TAM, (0, 0, 0, 0))
    for c in (CABEZA, CUERPO, *MANOS):
        ImageDraw.Draw(im).rectangle(c, fill=(100, 60, 60, 255))
    return im


def _mascaras(**mas) -> k.Mascaras:
    return k.Mascaras(cabeza=_mascara(CABEZA), manos=_mascara(*MANOS), **mas)


def _papel() -> Image.Image:
    return Image.new("RGB", TAM, (170, 170, 170))


def _caja(m: Image.Image):
    return k.binaria(m).getbbox()


# ── suelta ────────────────────────────────────────────────────────────────────────
def test_con_la_casilla_no_se_mueve():
    uno, dos = k.armar(_figura(), _papel(), Ficha(lado="izq"), k.Mascaras(), True, arte())
    assert _caja(uno.luz) == _figura().getchannel("A").getbbox()
    assert uno.imagen.getpixel((660, 300)) == (143, 104, 104)  # aclarada
    assert uno.imagen.getpixel((50, 50)) == (170, 170, 170)
    x0, _, x1, _ = _caja(dos.luz)  # más de cerca: ocupa más
    assert x1 - x0 > _caja(uno.luz)[2] - _caja(uno.luz)[0]


def test_sin_la_casilla_va_del_lado_y_del_tamano_que_dice():
    def caja(**f):
        return _caja(k.armar(_figura(), _papel(), Ficha(**f), k.Mascaras(), False, arte())[0].luz)

    izq, der, lejos = caja(lado="izq"), caja(lado="der"), caja(lado="der", distancia="lejos")
    assert izq[2] < 640 < der[0]
    assert lejos[3] - lejos[1] < 400 < der[3] - der[1]


def test_lo_que_tiene_que_verse_entero_no_se_tapa():
    casa = (300, 100, 700, 500)
    m = k.Mascaras(libre=_mascara(casa))
    uno = k.armar(_figura(), _papel(), Ficha(lado="der", libre="house"), m, False, arte())[0]
    al = uno.criatura.convert("L").point(lambda v: 255 if v != 128 else 0)
    assert al.getbbox()[0] >= casa[2] - 80
    assert 60 < uno.luz.getpixel((500, 300)) < 200  # la casa, a media luz


# ── abertura ──────────────────────────────────────────────────────────────────────
def _ventana(caja=(520, 20, 800, 380)) -> Image.Image:
    im = _papel()
    ImageDraw.Draw(im).rectangle(caja, outline=(0, 0, 0), width=6)
    return im


def test_el_hueco_sale_de_las_lineas_que_encierran_la_cabeza():
    hu = k.hueco(_ventana(), (660, 110))
    assert hu.getpixel((560, 300)) == 255 and hu.getpixel((100, 100)) == 0
    abierta = _papel()
    ImageDraw.Draw(abierta).line((520, 20, 520, 380), fill=(0, 0, 0), width=6)
    assert k.hueco(abierta, (660, 110)) is None  # no cierra: no hay hueco


def test_el_hueco_oscuro_no_necesita_lineas():
    im = _papel()
    ImageDraw.Draw(im).rectangle((500, 0, 800, 600), fill=(20, 20, 20))
    assert k.hueco(im, (660, 110)).getpixel((700, 400)) == 255
    assert k.hueco(im, None).getpixel((700, 400)) == 255


def test_por_la_ventana_pasan_la_cabeza_y_las_manos():
    f = Ficha(como="abertura", tapa="open window")
    uno = k.armar(_figura(), _ventana(), f, _mascaras(), True, arte())[0]
    assert uno.aviso == "" and uno.camino == "dibujo"
    assert uno.luz.getpixel((660, 100)) > 200  # la cabeza
    assert uno.luz.getpixel((515, 435)) > 200  # una mano, afuera del hueco
    assert uno.luz.getpixel((660, 600)) == 0  # el cuerpo queda detrás de la pared
    assert uno.imagen.getpixel((540, 340)) == k.AFUERA  # de noche por la ventana


def test_la_sombra_es_el_cuerpo_que_quedo_afuera_y_el_brazo_no_se_ve():
    im = _papel()
    ImageDraw.Draw(im).polygon([(400, 0), (640, 0), (560, 719), (320, 719)], fill=(20, 20, 20))
    brazo = (700, 300, 760, 420)
    f = Ficha(como="abertura", sombra=True)
    m = k.Mascaras(
        cabeza=_mascara((560, 40, 620, 100)), manos=_mascara(MANOS[0]), brazos=_mascara(brazo)
    )
    uno = k.armar(_figura(), im, f, m, True, arte())[0]
    tela, sombra = uno.imagen.getpixel((1150, 300)), uno.imagen.getpixel((680, 550))
    assert sum(sombra) < sum(tela) - 60  # más oscura que la tela, sin ser negra
    assert sum(sombra) > 120
    assert uno.criatura.getpixel((730, 360)) == k.GRIS  # el brazo quedó detrás


def test_sin_encontrar_el_hueco_va_entera_y_avisa():
    f = Ficha(como="abertura", tapa="door")
    uno = k.armar(_figura(), _papel(), f, _mascaras(), True, arte())[0]
    assert uno.aviso == "no_encontre_la_abertura"
    assert uno.luz.getpixel((660, 600)) > 200


# ── detrás ────────────────────────────────────────────────────────────────────────
def test_si_su_pose_alcanza_se_usa_su_dibujo():
    """Un mueble ancho: asoma la cabeza por arriba y no se ve ninguna mano."""
    mueble = _mascara((300, 200, 1000, 719))
    f = Ficha(como="detras", tapa="sofa", manos=0)
    uno = k.armar(_figura(), _papel(), f, _mascaras(tapa=mueble), False, arte())[0]
    assert uno.camino == "dibujo" and uno.aviso == ""
    x0, y0, x1, y1 = _caja(uno.luz)
    assert y1 <= 260 and x1 - x0 < 300


def test_si_ninguna_ubicacion_sirve_va_el_muneco():
    """Un tronco angosto, la cara de un lado y una sola mano: los brazos dibujados a los dos lados
    no lo permiten."""
    tronco = _mascara((560, 0, 720, 719))
    f = Ficha(como="detras", tapa="tree", tapa_vertical=True, lado="der", manos=1)
    m = _mascaras(tapa=tronco)
    assert k.lugar_que_cumple(_figura(), f, m, arte()) is None
    uno, _ = k.armar(_figura(), _papel(), f, m, False, arte())
    assert uno.camino == "muneco"
    der = _caja(uno.luz)
    otro = k.armar(
        _figura(), _papel(), f.model_copy(update={"lado": "izq"}), m, False, arte()
    )[0]  # fmt: skip
    izq = _caja(otro.luz)
    assert abs((TAM[0] - der[2]) - izq[0]) <= 2  # por la izquierda, en espejo
    # la criatura que se le muestra al modelo es la de ella, entera
    assert uno.criatura.getpixel((660, 600))[0] > uno.criatura.getpixel((660, 600))[1]


def test_ella_puede_elegir_su_dibujo_o_el_muneco():
    f = Ficha(como="detras", tapa="tree", tapa_vertical=True, lado="der", manos=1)
    m = _mascaras(tapa=_mascara((560, 0, 720, 719)))
    suyo = k.armar(_figura(), _papel(), f, m, False, arte(), "dibujo")[0]
    assert suyo.camino == "dibujo" and suyo.aviso == "sin_pose"
    ancho = f.model_copy(update={"manos": 0, "lado": "centro"})
    m = _mascaras(tapa=_mascara((300, 200, 1000, 719)))
    assert k.armar(_figura(), _papel(), ancho, m, False, arte(), "muneco")[0].camino == "muneco"


def test_sin_encontrar_lo_que_la_tapa_va_entera_y_avisa():
    uno = k.armar(
        _figura(), _papel(), Ficha(como="detras", tapa="tree"), _mascaras(), False, arte()
    )[0]  # fmt: skip
    assert uno.aviso == "no_encontre_lo_que_tapa"


def test_con_sombra_el_brazo_entra_unido_y_afuera_no_queda_negro():
    """Las manos salían sueltas y el cuerpo negro sobre negro (votos del 2026-12-31)."""
    al = _mascara((420, 200, 1100, 650))
    ImageDraw.Draw(al).rectangle((100, 560, 430, 640), fill=255)  # el brazo, del otro lado
    fig = Image.new("RGBA", al.size, (60, 40, 40, 0))
    fig.putalpha(al)
    lugar = _papel()
    ImageDraw.Draw(lugar).rectangle((300, 60, 620, 600), fill=(10, 10, 10))
    m = k.Mascaras(cabeza=_mascara((430, 210, 560, 330)), manos=_mascara((100, 560, 180, 640)))
    uno = k.armar(fig, lugar, Ficha(como="abertura", sombra=True), m, True, arte())[0]
    for x in (120, 200, 260, 400):  # de la mano al cuerpo, sin cortes
        assert uno.criatura.getpixel((x, 600)) != k.GRIS
    assert uno.criatura.getpixel((900, 400)) == k.GRIS  # el resto quedó del otro lado
    tela, sombra = (sum(uno.imagen.getpixel(p)) for p in ((1200, 200), (900, 400)))
    assert sombra < tela * 0.5
    assert min(uno.imagen.getpixel((340, 300))) > 25
