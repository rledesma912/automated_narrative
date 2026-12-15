"""Spec-790 y Spec-890: el arte (plantillas, composiciones, tonos, luces) y lo que hace Python con
las imágenes (color, apoyo)."""

import pytest
from PIL import Image, ImageDraw, ImageStat

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura.arte import arte


def _color(w=320, h=180, rgb=(30, 120, 140)) -> Image.Image:
    return Image.new("RGB", (w, h), rgb)


def test_arte_tiene_las_4_plantillas_y_los_tonos():
    a = arte()
    assert list(a.plantillas) == ["A_der", "A_izq", "C_primer_plano", "B_lugar"]  # D21
    assert {"gris_azul", "verde", "azul", "gris_frio", "halloween"} <= set(a.tonos)


def test_el_tono_sale_del_lugar():  # D25
    a = arte()
    assert a.tono_del_lugar("Un bosque de pinos y una torre") == "gris_azul"  # Spec-820 D4
    assert a.tono_del_lugar("Un campo con un maizal") == "verde"
    assert a.tono_del_lugar("El muelle del puerto, de noche") == "azul"
    assert a.tono_del_lugar("Una casa vieja en un pueblo") == a.tono_por_defecto
    assert (
        a.tono_del_lugar("Una mansión en el bosque. Es Halloween.") == "halloween"
    )  # la excepción gana
    assert a.tono_valido("halloween", "bosque") == "halloween"  # lo elegido manda
    assert a.tono_valido("no_existe", "mar") == "azul"


def test_blanco_y_negro_y_desaturado():
    a = arte()
    im, alfa = _color(), Image.new("L", (320, 180), 0)
    byn = im_.colorear(im, alfa, "byn", "verde", a)
    r, g, b = byn.split()
    assert r.tobytes() == g.tobytes() == b.tobytes()
    sat = ImageStat.Stat(im_.desaturar(im, 40).convert("HSV").split()[1]).mean[0]
    assert sat <= 41


def test_desaturar_respeta_los_acentos_calidos():
    im = _color()
    ImageDraw.Draw(im).rectangle((10, 10, 60, 60), fill=(255, 110, 10))  # la calabaza
    out = im_.desaturar(im, 20)
    assert out.getpixel((35, 35))[0] > 200 and out.getpixel((35, 35))[2] < 60


def test_apoyo_detecta_si_pisa_el_piso_o_va_cortada():
    parada = Image.new("RGBA", (200, 400), (0, 0, 0, 0))
    d = ImageDraw.Draw(parada)
    d.rectangle((90, 0, 110, 380), fill=(255, 255, 255, 255))
    d.rectangle((60, 380, 75, 399), fill=(255, 255, 255, 255))
    d.rectangle((125, 380, 140, 399), fill=(255, 255, 255, 255))
    cortada = Image.new("RGBA", (200, 400), (0, 0, 0, 0))
    ImageDraw.Draw(cortada).rectangle((20, 0, 180, 399), fill=(255, 255, 255, 255))
    assert im_.apoyo(parada) == "piso"
    assert im_.apoyo(cortada) == "borde"


# ── Spec-820: la luz de Yael ──────────────────────────────────────────────────────
def _figura_en_cuadro(a):
    alfa = Image.new("L", (a.lienzo.ancho, a.lienzo.alto), 0)
    ImageDraw.Draw(alfa).rectangle((700, 150, 1000, 700), fill=255)
    return alfa


def _lisa(a, gris):
    return Image.new("RGB", (a.lienzo.ancho, a.lienzo.alto), (gris, gris, gris))


def test_en_halloween_el_naranja_sale_de_la_calabaza():  # Spec-860 D2
    a = arte()
    im = _lisa(a, 80)
    im.paste((255, 140, 20), (820, 500, 900, 560))
    out = im_.colorear(im, _figura_en_cuadro(a), "desaturado", "halloween", a)
    r, _, b = out.getpixel((860, 600))
    assert r > b + 10  # al lado de la calabaza
    assert out.getpixel((850, 180)) == (80, 80, 80)  # la cabeza, gris
    assert out.getpixel((200, 500)) == (80, 80, 80)  # el fondo


# ── Spec-890: las opciones con la casilla y las de antes ─────────────────────────
def test_arte_tiene_las_4_composiciones_y_no_chocan_con_las_plantillas():
    a = arte()
    assert list(a.opciones(False)) == list(a.plantillas)
    assert list(a.opciones(True)) == ["dibujo_1", "dibujo_2", "dibujo_3", "dibujo_4"]  # D2
    assert a.opciones(True)["dibujo_1"] == "Como la dibujaste 1"
    assert not set(a.composiciones) & set(a.plantillas)
    # las tandas de antes (Spec-840) se siguen viendo con su nombre
    assert a.nombres()["fiel"] == "Como la dibujaste"
    assert a.nombres()["parecida_pose"] == "Parecida: otra pose"
    assert a.nombres()["con_niebla"] == "La primera, con un poco de niebla"
    assert len(a.nombres()) == 13


def test_una_clave_repetida_no_carga():
    import yaml
    from pydantic import ValidationError

    from src.application.services.miniatura.arte import CONFIG, Arte

    datos = yaml.safe_load((CONFIG / "arte.yaml").read_text(encoding="utf-8"))
    datos["nombres_viejos"]["A_der"] = "Otra"
    with pytest.raises(ValidationError):
        Arte.model_validate(datos)


def test_el_azul_se_ve_azulado():
    """D8: Yael eligió el «más acentuado»: el tinte de los medios tonos se nota (b − r ≥ 30)."""
    a = arte()
    gris = Image.linear_gradient("L").resize((320, 180)).convert("RGB")
    out = im_.colorear(gris, Image.new("L", (320, 180), 0), "desaturado", "gris_azul", a)
    r, _, b = out.getpixel((160, 90))
    assert b - r >= 30


def test_las_luces_de_la_890_y_la_de_siempre():
    """Spec-890 D4: las 4 respuestas a «¿De dónde viene la luz?»; la primera es la de siempre y
    una luz que no existe cae a ella. Ningún pedido trae niebla."""
    a = arte()
    assert list(a.luces) == ["oscuro", "luna", "atras", "cerca"]
    assert a.luz_por_defecto == "oscuro"
    assert a.luz_valida("cerca") == "cerca" and a.luz_valida("faroles") == "oscuro"
    for luz in a.luces.values():
        assert luz.nombre and luz.ayuda
        assert not any(w in luz.pedido.lower() for w in ("fog", "mist", "haze"))
    assert a.tapa.votos == 3 and a.tapa.cosas == 10


def test_arte_sin_luces_no_carga():
    import yaml
    from pydantic import ValidationError

    from src.application.services.miniatura.arte import CONFIG, Arte

    datos = yaml.safe_load((CONFIG / "arte.yaml").read_text(encoding="utf-8"))
    datos["luces"] = {}
    with pytest.raises(ValidationError):
        Arte.model_validate(datos)


def test_la_luz_de_una_lampara_en_la_pared_no_queda_en_parches():
    """Spec-890: la pared iluminada (cálida, poco saturada, brillo medio) toma el tono del lugar
    entera, sin bordes duros; la pantalla de la lámpara y los ojos rojos quedan."""
    a = arte()
    w, h = 400, 200
    pared = Image.new("HSV", (w, h))
    pared.putdata([(22, 110, 90 + round(70 * x / w)) for _ in range(h) for x in range(w)])
    im = pared.convert("RGB")
    ImageDraw.Draw(im).rectangle((20, 20, 60, 60), fill=(250, 200, 150))  # la pantalla
    ImageDraw.Draw(im).ellipse((300, 30, 310, 40), fill=(230, 20, 15))  # un ojo rojo
    out = im_.colorear(im, Image.new("L", (w, h), 0), "desaturado", "gris_azul", a)
    fila = [out.getpixel((x, 150)) for x in range(80, w)]
    assert all(b >= r for r, _, b in fila)  # toda la pared, azulada
    assert max(abs(p[0] - q[0]) for p, q in zip(fila, fila[1:], strict=False)) <= 3  # sin saltos
    r, _, b = out.getpixel((40, 40))
    assert r > b + 30  # la pantalla, cálida
    r, _, b = out.getpixel((305, 35))
    assert r > b + 80  # el ojo, rojo
