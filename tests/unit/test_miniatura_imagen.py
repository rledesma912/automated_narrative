"""Spec-790: lo que hace Python con las imágenes (arte, color, fundido, apoyo)."""

import pytest
from PIL import Image, ImageDraw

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
    assert im_.saturacion(im_.desaturar(im, 40)) <= 41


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


def test_la_foto_del_escenario_se_pide_en_positivo():
    """D27: con cfg 1 nombrar algo con «no» lo trae (E11c: ventanas y casas)."""
    import re

    from src.application.services.miniatura.arte import texto

    plantilla = texto("fotografiar_escenario", descripcion="")
    assert not re.search(r"\b(no|not|without|nobody|never)\b", plantilla, re.I), plantilla


def test_scribble_lineas_blancas_sobre_negro():
    from src.application.services.miniatura import imagen as im_

    boceto = Image.new("RGB", (100, 100), (200, 200, 200))  # papel gris
    boceto.paste((20, 20, 20), (40, 0, 45, 100))  # una línea de lápiz
    s = im_.scribble(boceto)
    assert s.getpixel((10, 10)) == (0, 0, 0)
    assert s.getpixel((42, 50))[0] > 240


def test_detras_solo_en_las_plantillas_de_arte():
    from src.application.services.miniatura.arte import arte

    assert arte().fundido.detras_en == ["A_der"]  # una sola: las 4 tienen que ser distintas


# ── Spec-820: la luz de Yael ──────────────────────────────────────────────────────
def _figura_en_cuadro(a):
    alfa = Image.new("L", (a.lienzo.ancho, a.lienzo.alto), 0)
    ImageDraw.Draw(alfa).rectangle((700, 150, 1000, 700), fill=255)
    return alfa


def test_los_modos_salen_de_la_plantilla():  # D3
    a = arte()
    assert a.plantillas["A_der"].modo == a.plantillas["A_izq"].modo == "respeta"
    assert a.plantillas["C_primer_plano"].modo == a.plantillas["B_lugar"].modo == "reinterpreta"
    assert a.foto("A_der") == (a.modos["respeta"].cambio, a.modos["respeta"].fuerza)
    assert a.foto("B_lugar")[1] == a.plantillas["B_lugar"].fuerza  # la de la plantilla manda


def test_un_modo_que_no_existe_no_carga():
    import pytest

    from src.application.services.miniatura.arte import Arte

    datos = arte().model_dump()
    datos["plantillas"]["A_der"]["modo"] = "otro"
    with pytest.raises(ValueError):
        Arte.model_validate(datos)


def test_iluminar_el_fondo_aclara_lo_lejano_y_deja_oscuro_lo_cercano():
    a = arte()
    fondo = Image.new("RGB", (a.lienzo.ancho, a.lienzo.alto), (20, 20, 20))
    fondo.paste((110, 110, 110), (0, 0, 640, 300))  # niebla tenue arriba a la izquierda
    out = im_.iluminar_fondo(fondo, a)
    assert out.getpixel((300, 120))[0] in range(70, 120)  # la niebla, gris (Spec-860)
    assert out.getpixel((1000, 600))[0] < 40  # lo oscuro sigue oscuro


def test_la_composicion_pone_la_figura_en_silueta_con_halo_y_ojos():
    a = arte()
    fondo = Image.new("RGB", (a.lienzo.ancho, a.lienzo.alto), (60, 60, 60))
    f = Image.new("RGBA", (300, 550), (180, 180, 180, 255))
    ImageDraw.Draw(f).rectangle((200, 60, 230, 90), fill=(255, 230, 60, 255))  # un ojo
    alfa = im_.alfa_en_cuadro(f, (700, 150), a)
    comp = im_.componer_con_luz(fondo, f, (700, 150), alfa, a)
    assert comp.getpixel((750, 500))[0] <= a.luz.silueta_techo  # la figura, oscura
    junto = 1000 + round(a.luz.halo.radio * a.lienzo.alto / 3)
    assert comp.getpixel((junto, 400))[0] > 45  # el halo, pegado a la figura y tenue
    assert comp.getpixel((1000 + round(a.luz.halo.radio * a.lienzo.alto * 3), 400))[0] < 75
    r, g, b = comp.getpixel((915, 225))
    assert r > 200 and b < 120  # el ojo, amarillo


def test_la_guia_pone_la_figura_cerca_el_halo_lejos_y_el_tronco_mas_cerca():
    a = arte()
    alfa = _figura_en_cuadro(a)
    comp = Image.new("RGB", alfa.size, (30, 30, 30))
    sin = im_.profundidad(comp, alfa, a)
    assert sin.getpixel((850, 400))[0] == 255  # la figura, cerca
    junto = 1000 + round(a.luz.profundidad_anillo * a.lienzo.alto / 3)
    assert sin.getpixel((junto, 400))[0] < 60  # el halo, lejos
    tronco = im_.mascara_tronco(alfa, a)
    con = im_.profundidad(comp, alfa, a, tronco)
    x = round(700 + a.luz.tronco.centro * 300)
    assert con.getpixel((x, 400))[0] == 255 > con.getpixel((960, 400))[0]  # el tronco tapa


def test_el_tronco_va_de_arriba_a_abajo_y_deja_ver_la_cabeza():
    a = arte()
    alfa = _figura_en_cuadro(a)
    t = im_.mascara_tronco(alfa, a)
    x = round(700 + a.luz.tronco.centro * 300)
    assert t.getpixel((x, 0)) > 200 and t.getpixel((x, a.lienzo.alto - 1)) > 200
    assert t.getpixel((990, 200)) == 0  # el costado de la cabeza queda a la vista
    assert im_.mascara_tronco(Image.new("L", alfa.size, 0), a) is None


def test_despegar_aclara_alrededor_y_no_la_figura():
    a = arte()
    foto = Image.new("RGB", (a.lienzo.ancho, a.lienzo.alto), (60, 60, 60))
    figura = _figura_en_cuadro(a)
    out = im_.despegar(foto, figura, a)
    junto = 1000 + round(a.luz.despegar.anillo * a.lienzo.alto / 3)
    assert out.getpixel((junto, 400))[0] > 70  # el anillo
    assert out.getpixel((850, 400)) == (60, 60, 60)  # la figura, igual
    assert out.getpixel((100, 400)) == (60, 60, 60)  # lejos, igual


def test_mate_aplasta_los_reflejos_y_deja_los_ojos():  # D7
    a = arte()
    foto = Image.new("RGB", (a.lienzo.ancho, a.lienzo.alto), (20, 20, 20))
    foto.paste((200, 200, 200), (800, 400, 860, 460))  # un brillo de plástico en el cuerpo
    foto.paste((255, 210, 40), (900, 250, 930, 280))  # un ojo
    out = im_.mate(foto, _figura_en_cuadro(a), a)
    assert out.getpixel((830, 430))[0] < 120
    r, g, b = out.getpixel((915, 265))
    assert r > 230 and b < 80


def _lisa(a, gris):
    return Image.new("RGB", (a.lienzo.ancho, a.lienzo.alto), (gris, gris, gris))


def test_la_foto_siempre_queda_de_noche():  # Spec-860
    a = arte()
    dia = _lisa(a, 90)
    dia.paste((255, 140, 20), (600, 300, 680, 380))  # la calabaza encendida
    out = im_.controlar_luz(dia, a)
    assert im_.brillo(out) < 45
    assert out.getpixel((640, 340)) == (255, 140, 20)
    oscura = Image.new("RGB", (a.lienzo.ancho, a.lienzo.alto), (0, 0, 0))
    oscura.paste((40, 40, 40), (0, 0, 640, 720))
    sube = im_.controlar_luz(oscura, a)
    assert im_.brillo(sube) > im_.brillo(oscura) and sube.getpixel((1000, 300)) == (0, 0, 0)
    luz = im_.medir_luz(out)
    assert set(luz) == {"media", "p5", "p95"}


def test_los_bancos_se_ven_abajo_y_no_tapan_la_figura():  # Spec-860 D5
    a = arte()
    figura = _figura_en_cuadro(a)
    out = im_.poner_niebla(_lisa(a, 10), figura, 7, a)
    cielo = im_.brillo(out.crop((0, 0, 600, 150)))
    piso = im_.brillo(out.crop((0, 450, 600, 720)))
    assert piso > cielo + 8
    assert out.getpixel((850, 250)) == (10, 10, 10)  # la figura


@pytest.mark.parametrize(
    ("caja", "espejo"), [([70, 0, 300, 720], False), ([700, 0, 930, 720], True)]
)
def test_en_un_interior_la_niebla_entra_por_la_ventana(caja, espejo):  # Spec-860 D6
    a = arte()
    m = im_.niebla_de_ventana((a.lienzo.ancho, a.lienzo.alto), caja, 7)
    if espejo:
        m = m.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    pie, lejos = m.crop((90, 600, 400, 720)), m.crop((1000, 200, 1280, 720))
    assert im_.brillo(pie) > 40 and im_.brillo(lejos) < 10
    sin = im_.niebla_de_ventana((a.lienzo.ancho, a.lienzo.alto), [], 7)
    assert im_.brillo(sin.crop((0, 0, 1280, 450))) < 2 < im_.brillo(sin.crop((0, 660, 1280, 720)))


def test_la_figura_clara_no_va_en_silueta():  # Spec-860
    a = arte()
    blanca = Image.new("RGBA", (100, 100), (200, 200, 200, 255))
    assert im_.es_clara(blanca, a)
    assert not im_.es_clara(Image.new("RGBA", (100, 100), (40, 40, 40, 255)), a)
    assert not im_.es_clara(Image.new("RGBA", (100, 100), (0, 0, 0, 0)), a)


def test_en_halloween_el_naranja_sale_de_la_calabaza():  # Spec-860 D2
    a = arte()
    im = _lisa(a, 80)
    im.paste((255, 140, 20), (820, 500, 900, 560))
    out = im_.colorear(im, _figura_en_cuadro(a), "desaturado", "halloween", a)
    r, _, b = out.getpixel((860, 600))
    assert r > b + 10  # al lado de la calabaza
    assert out.getpixel((850, 180)) == (80, 80, 80)  # la cabeza, gris
    assert out.getpixel((200, 500)) == (80, 80, 80)  # el fondo


def test_si_la_foto_apago_los_ojos_vuelven_y_si_no_no_se_toca():
    a = arte()
    figura = _figura_en_cuadro(a)
    comp = Image.new("RGB", figura.size, (20, 20, 20))
    comp.paste((255, 215, 70), (900, 250, 930, 280))  # el ojo de la composición
    apagada = Image.new("RGB", figura.size, (20, 20, 20))
    r, g, b = im_.devolver_ojos(apagada, comp, figura, a).getpixel((915, 265))
    assert r > 200 and b < 120
    con_ojos = apagada.copy()
    con_ojos.paste((255, 210, 40), (850, 250, 870, 270))  # la foto puso los ojos en otro lado
    assert im_.devolver_ojos(con_ojos, comp, figura, a) is con_ojos
    afuera = Image.new("L", figura.size, 0)  # la cabeza ya no está ahí: no se pinta
    assert im_.devolver_ojos(apagada, comp, afuera, a) is apagada


def test_la_corteza_es_oscura_y_con_vetas():
    a = arte()
    alfa = _figura_en_cuadro(a)
    tronco = im_.mascara_tronco(alfa, a)
    out = im_.pegar_tronco(Image.new("RGB", alfa.size, (200, 200, 200)), tronco, 7, a)
    x = round(700 + a.luz.tronco.centro * 300)
    columna = [out.getpixel((x, y))[0] for y in range(0, a.lienzo.alto, 10)]
    assert max(columna) <= a.luz.tronco.oscuro[1] and max(columna) - min(columna) > 20


def test_contar_ojos_nota_una_cabeza_de_mas():  # tanda 18
    im = Image.new("RGB", (1280, 720), (30, 30, 30))
    d = ImageDraw.Draw(im)
    for x in (900, 980):
        d.ellipse((x, 200, x + 30, 230), fill=(255, 210, 40))
    assert im_.contar_ojos(im) == 2
    for x in (200, 280):
        d.ellipse((x, 150, x + 30, 180), fill=(255, 210, 40))
    assert im_.contar_ojos(im) == 4


# ── Spec-840: la composición de Yael ──────────────────────────────────────────────
def _boceto(fondo=(96, 96, 96), caja=(400, 150, 700, 600), tam=(1280, 720)) -> Image.Image:
    im = Image.new("RGB", tam, fondo)
    ImageDraw.Draw(im).rectangle(caja, fill=(0, 0, 0))
    return im


def test_arte_tiene_las_4_composiciones_y_no_chocan_con_las_plantillas():
    a = arte()
    assert list(a.opciones(False)) == list(a.plantillas)
    assert list(a.opciones(True)) == ["fiel", "fiel_foto", "parecida_angulo", "parecida_pose"]
    assert a.opciones(True)["fiel"] == "Como la dibujaste"  # P4
    assert not set(a.composiciones) & set(a.plantillas)
    assert a.foto("fiel") == (a.modos["respeta"].cambio, a.modos["respeta"].fuerza)
    assert a.foto("fiel_foto") == (a.modos["reinterpreta"].cambio, a.modos["reinterpreta"].fuerza)
    assert len(a.nombres()) == 8


def test_una_clave_repetida_o_un_modo_que_no_existe_no_carga():
    import pytest
    import yaml

    from src.application.services.miniatura.arte import CONFIG, Arte

    datos = yaml.safe_load((CONFIG / "arte.yaml").read_text(encoding="utf-8"))
    repetida = {**datos, "composiciones": {**datos["composiciones"]}}
    repetida["composiciones"]["A_der"] = repetida["composiciones"].pop("fiel")
    with pytest.raises(ValueError):
        Arte.model_validate(repetida)
    sin_modo = {**datos, "composiciones": {**datos["composiciones"]}}
    sin_modo["composiciones"]["fiel"] = {"nombre": "x", "modo": "no_existe"}
    with pytest.raises(ValueError):
        Arte.model_validate(sin_modo)


def test_el_azul_se_ve_azulado():
    """D8: Yael eligió el «más acentuado»: el tinte de los medios tonos se nota (b − r ≥ 30)."""
    a = arte()
    gris = Image.linear_gradient("L").resize((320, 180)).convert("RGB")
    out = im_.colorear(gris, Image.new("L", (320, 180), 0), "desaturado", "gris_azul", a)
    r, _, b = out.getpixel((160, 90))
    assert b - r >= 30


def test_la_figura_del_boceto_con_fondo_gris_o_blanco():
    for fondo in [(96, 96, 96), (255, 255, 255)]:
        assert im_.figura_del_boceto(_boceto(fondo)).getbbox() == (400, 150, 701, 601)


def test_en_su_lugar_deja_la_figura_donde_la_dibujo_y_corta_lo_que_invento():
    """D1 + S0d: la pieza no se mueve; lo que salió fuera del boceto (una pierna) se va."""
    a = arte()
    pieza = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    ImageDraw.Draw(pieza).rectangle((400, 150, 700, 600), fill=(30, 30, 30, 255))  # el cuerpo
    ImageDraw.Draw(pieza).rectangle((150, 500, 260, 715), fill=(30, 30, 30, 255))  # inventado
    f, alfa = im_.en_su_lugar(pieza, _boceto(), a)
    caja = alfa.point(lambda v: 255 if v > 128 else 0).getbbox()
    assert caja is not None and abs(caja[0] - 400) <= 16 and abs(caja[3] - 601) <= 16
    assert alfa.getpixel((200, 650)) == 0  # la pierna inventada ya no está
    assert f.size == (1280, 720) and f.getchannel("A").tobytes() == alfa.tobytes()


def test_la_guia_son_sus_dos_bocetos_juntos():
    a = arte()
    esc = Image.new("RGB", (1280, 720), (96, 96, 96))
    d = ImageDraw.Draw(esc)
    d.line((0, 400, 1280, 400), fill=(0, 0, 0), width=4)  # una línea del escenario
    guia = im_.guia_bocetos(_boceto(), esc, a).convert("L")
    assert guia.getpixel((100, 400)) > 200  # la línea del escenario, fuera de la figura
    assert guia.getpixel((550, 400)) < 50  # detrás de la figura no se ve
    assert max(guia.getpixel((x, 375)) for x in range(395, 410)) > 200  # el contorno


def test_las_lineas_de_una_escena_sin_texturas_y_con_el_contorno():
    esc = Image.new("RGB", (1280, 720), (40, 40, 40))
    ImageDraw.Draw(esc).rectangle((100, 100, 500, 500), fill=(220, 220, 220))  # una ventana
    fig = Image.new("L", (1280, 720), 0)
    ImageDraw.Draw(fig).rectangle((800, 200, 1000, 700), fill=255)
    g = im_.lineas_de_escena(esc, fig).convert("L")
    assert max(g.getpixel((x, 300)) for x in range(90, 115)) > 200  # el borde de la ventana
    assert max(g.getpixel((x, 400)) for x in range(790, 815)) > 200  # el contorno de la figura
    assert g.getpixel((300, 300)) == 0 and g.getpixel((900, 400)) == 0  # lo liso, sin líneas


def test_las_luces_calidas_solo_dentro_de_la_figura():
    im = Image.new("RGB", (320, 180), (20, 20, 25))
    d = ImageDraw.Draw(im)
    d.ellipse((40, 40, 70, 70), fill=(255, 140, 40))  # la lámpara
    d.ellipse((200, 60, 210, 70), fill=(255, 40, 20))  # un ojo
    fig = Image.new("L", (320, 180), 0)
    ImageDraw.Draw(fig).rectangle((180, 20, 260, 170), fill=255)
    out = im_.sin_calidos_afuera(im, fig)
    r, g, b = out.getpixel((55, 55))
    assert abs(r - b) <= 2  # la lámpara, en gris
    assert out.getpixel((205, 65)) == (255, 40, 20)  # el ojo, igual


def _escena_roja() -> tuple[Image.Image, Image.Image, Image.Image, Image.Image]:
    """(sin_color, figura, foto, comp): dos ojos apagados y una mancha naranja en el pecho."""
    figura = Image.new("L", (640, 360), 0)
    ImageDraw.Draw(figura).rectangle((150, 50, 350, 340), fill=255)
    sin_color = Image.new("RGB", (640, 360), (30, 32, 35))
    foto, comp = sin_color.copy(), sin_color.copy()
    for x in (220, 260):
        ImageDraw.Draw(foto).ellipse((x, 100, x + 6, 106), fill=(220, 30, 25))
        ImageDraw.Draw(comp).ellipse((x, 100, x + 8, 108), fill=(255, 215, 70))
    ImageDraw.Draw(sin_color).rectangle((200, 200, 240, 230), fill=(190, 90, 30))
    return sin_color, figura, foto, comp


def _en_su_lugar(color="desaturado", tono="gris_azul", rojos=True, limpiar=True):
    sin_color, figura, foto, comp = _escena_roja()
    a = arte()
    out = im_.colorear_en_su_lugar(sin_color, figura, foto, comp, color, tono, rojos, limpiar, a)
    return out, im_.colorear(sin_color, figura, color, tono, a)


def test_los_ojos_rojos_vuelven_y_la_mancha_naranja_se_va():  # Spec-840 D14, D15
    out, antes = _en_su_lugar()
    for x in (223, 263):
        r, g, b = out.getpixel((x, 103))
        assert r > 180 and r - max(g, b) > 80
    r, g, b = antes.getpixel((220, 215))
    assert r > b + 60  # antes quedaba naranja
    r, g, b = out.getpixel((220, 215))
    assert b > r
    assert out.getpixel((500, 180)) == antes.getpixel((500, 180))  # el resto, igual


@pytest.mark.parametrize(
    "caso",
    [
        {"color": "byn"},
        {"tono": "halloween"},
        {"rojos": False, "limpiar": False},
    ],
)
def test_no_se_retoca_en_byn_halloween_ni_con_algo_calido_a_proposito(caso):
    out, antes = _en_su_lugar(**caso)
    assert out.tobytes() == antes.tobytes()


def test_sin_ojos_en_la_foto_no_se_inventan_ni_se_limpia():
    sin_color, figura, _, comp = _escena_roja()
    a = arte()
    out = im_.colorear_en_su_lugar(
        sin_color, figura, sin_color, Image.new("RGB", comp.size), "desaturado", "gris_azul",
        True, True, a,
    )  # fmt: skip
    assert out.tobytes() == im_.colorear(sin_color, figura, "desaturado", "gris_azul", a).tobytes()


def test_si_el_recorte_trae_otra_cosa_vale_la_figura_de_la_composicion():  # Spec-840 D17
    a = arte()
    alfa, lampara, corrida = (Image.new("L", (640, 360), 0) for _ in range(3))
    ImageDraw.Draw(alfa).rectangle((100, 50, 250, 340), fill=255)
    ImageDraw.Draw(lampara).rectangle((400, 150, 450, 200), fill=255)
    ImageDraw.Draw(corrida).rectangle((130, 60, 280, 350), fill=255)
    assert im_.figura_o_composicion(lampara, alfa, a).tobytes() == alfa.tobytes()
    assert im_.figura_o_composicion(corrida, alfa, a) is corrida


def test_el_segundo_ojo_se_encuentra_aunque_la_cabeza_se_haya_movido():  # tanda 8
    sin_color, figura, foto, comp = _escena_roja()
    foto = sin_color.copy()
    for x in (220, 262):
        ImageDraw.Draw(foto).ellipse((x, 260, x + 6, 266), fill=(220, 30, 25))
    assert len(im_.ojos_rojos(foto, comp, figura, arte())) == 2


def test_cuenta_las_figuras_grandes_y_no_las_gotas():  # Spec-860: dos criaturas
    m = Image.new("L", (1280, 720), 0)
    d = ImageDraw.Draw(m)
    d.rectangle((100, 100, 400, 700), fill=255)
    d.rectangle((600, 100, 630, 130), fill=255)  # una gota
    assert im_.contar_figuras(m) == 1
    d.rectangle((800, 100, 1100, 700), fill=255)
    assert im_.contar_figuras(m) == 2
    assert im_.contar_figuras(Image.new("L", (1280, 720), 0)) == 0


def test_una_ventana_demasiado_ancha_se_queda_en_lo_claro():  # Spec-860 D6
    a = arte()
    im = _lisa(a, 10)
    im.paste((90, 90, 90), (100, 0, 400, 500))
    x0, _, x1, _ = im_.ajustar_ventana(im, [96, 32, 653, 715], a)
    assert x1 - x0 == a.luz.bancos.ventana_ancho and 60 <= x0 <= 120
    assert im_.ajustar_ventana(im, [70, 0, 300, 700], a) == [70, 0, 300, 700]
    assert im_.ajustar_ventana(im, [], a) == []
