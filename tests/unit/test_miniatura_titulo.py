"""Spec-850: el texto en la miniatura (sin GPU ni IA)."""

import pytest
from PIL import Image, ImageChops, ImageDraw

from src.application.services.miniatura import titulo
from src.application.services.miniatura.arte import Arte
from src.application.services.miniatura.arte import arte as cargar_arte
from src.domain.thumbnail import Batch, Thumbnail, ThumbnailImage, ThumbnailInput

DISENOS = list(cargar_arte().titulo.disenos)


def _tanda(carpeta, texto="No abras la puerta", n=2, caja=(800, 60, 1100, 720), **campos):
    (carpeta / "tanda_1").mkdir(parents=True, exist_ok=True)
    claves = ["fiel", "fiel_foto", "parecida_angulo", "parecida_pose"][:n]
    for k in claves:
        im = Image.new("RGB", (1280, 720), (18, 20, 22))
        alfa = Image.new("L", im.size)
        ImageDraw.Draw(alfa).rectangle(caja, fill=255)
        im.paste((60, 60, 60), caja)
        im.save(carpeta / f"tanda_1/{k}.jpg", quality=90)
        alfa.save(carpeta / f"tanda_1/{k}_alfa.png")
    return Thumbnail(
        story_id="s",
        input=ThumbnailInput(title_text=texto, **campos),
        batches=[
            Batch(
                n=1,
                seed=1,
                color="desaturado",
                tone="gris_frio",
                images=[ThumbnailImage(template=k, file=f"tanda_1/{k}.jpg") for k in claves],
            )
        ],
    )


def test_pone_los_dos_disenos_en_imagenes_distintas_y_no_toca_las_de_siempre(tmp_path):
    th = _tanda(tmp_path)
    antes = {p.name: p.read_bytes() for p in (tmp_path / "tanda_1").glob("*.jpg")}
    assert titulo.poner(th, tmp_path)
    ts = th.last_batch.titles
    assert {t.design for t in ts} == set(DISENOS)
    assert len({t.template for t in ts}) == 2
    assert all((tmp_path / t.file).exists() for t in ts)
    assert all((tmp_path / "tanda_1" / k).read_bytes() == v for k, v in antes.items())


@pytest.mark.parametrize("diseno", DISENOS)
@pytest.mark.parametrize("texto", ["No abras la puerta", "3 historias de terror para no dormir"])
def test_ningun_lugar_tapa_la_cara_ni_la_duracion(diseno, texto):
    a = cargar_arte()
    im = Image.new("RGB", (1280, 720), (18, 20, 22))
    alfa = Image.new("L", im.size)
    ImageDraw.Draw(alfa).rectangle((700, 60, 1000, 720), fill=255)
    ls = titulo.lugares(im, alfa, texto, diseno, a)
    assert ls
    ancho, alto = a.titulo.duracion
    for c in ls:
        assert not (c.x + c.ancho > 1280 - ancho and c.y + c.alto > 720 - alto)
        real = (
            titulo.bloque(titulo.palabras(texto), c.renglones, c.px, a.titulo.disenos[diseno], a)[
                1
            ].size
            if c is ls[0]
            else (0, 0)
        )
        assert real[0] <= c.ancho and real[1] <= c.alto  # la medida estimada alcanza
        cara = (700 - 8, 60, 1000 + 8, 60 + 300)
        ancho_tapado = min(c.x + c.ancho, cara[2]) - max(c.x, cara[0])
        alto_tapado = min(c.y + c.alto, cara[3]) - max(c.y, cara[1])
        tapado = max(0, ancho_tapado) * max(0, alto_tapado)
        assert tapado / (c.ancho * c.alto) < 0.03


def _calavera(carpeta, texto="Quedate inmóvil y en silencio"):
    """Una figura que ocupa casi todo, oscura salvo la cabeza (el wendigo de la Spec-950)."""
    th = _tanda(carpeta, texto=texto, caja=(60, 0, 1220, 720))
    cabeza = (300, 200, 560, 460)
    for i in th.last_batch.images:
        im = Image.new("RGB", (1280, 720), (12, 14, 16))
        im.paste((90, 95, 100), cabeza)
        im.save(carpeta / i.file, quality=90)
    return th, cabeza


def test_una_figura_que_ocupa_todo_lleva_el_texto_sin_tapar_lo_que_se_ve(tmp_path):  # Spec-950
    a = cargar_arte()
    th, cabeza = _calavera(tmp_path)
    for i in th.last_batch.images:
        im, alfa = (
            Image.open(tmp_path / f)
            for f in (i.file, i.file.replace(".", "_alfa.", 1)[:-3] + "png")
        )
        assert not titulo.lugares(im.convert("RGB"), alfa, th.input.title_text, "grande", a)
    assert titulo.poner(th, tmp_path)
    assert {t.design for t in th.last_batch.titles} == set(DISENOS)
    for t in th.last_batch.titles:
        assert not t.revisar
        d = a.titulo.disenos[t.design]
        w, h = titulo.bloque(titulo.palabras(t.text), t.lines, t.px, d, a)[1].size
        tapado = max(0, min(t.x + w, cabeza[2]) - max(t.x, cabeza[0])) * max(
            0, min(t.y + h, cabeza[3]) - max(t.y, cabeza[1])
        )
        assert tapado / (w * h) < 0.12
    antes = [(t.x, t.y) for t in th.last_batch.titles]
    assert titulo.otro_lugar(th, tmp_path, "sobrio")
    assert [(t.x, t.y) for t in th.last_batch.titles] != antes


@pytest.mark.parametrize("texto", ["No abras la puerta", "x" * 60, "a " * 30, "Uno"])
def test_siempre_se_pone_y_avisa_si_puede_tapar(tmp_path, texto):  # Spec-950
    th = _tanda(tmp_path, texto=texto, caja=(0, 0, 1280, 720))
    for i in th.last_batch.images:  # toda la foto brilla: no hay lugar bueno
        Image.new("RGB", (1280, 720), (255, 90, 10)).save(tmp_path / i.file, quality=90)
    assert titulo.poner(th, tmp_path)
    assert {t.design for t in th.last_batch.titles} == set(DISENOS)
    assert all(t.revisar for t in th.last_batch.titles)


def test_la_y_no_queda_sola_si_hay_otro_corte():  # Spec-950 D7
    a = cargar_arte()
    d = a.titulo.disenos["grande"]
    ps = titulo.palabras("Quedate inmóvil y en silencio")
    assert [1, 1, 1, 2] in list(titulo._cortes(ps, d, a))
    assert [1, 1, 1, 2] not in titulo._cortes_sin_sueltas(ps, d, a)
    assert titulo._cortes_sin_sueltas(["Y", "LA"], d, a)


def test_los_cortes_a_mano_son_parejos():  # Spec-950 D3
    c = titulo.cortes_a_mano("Quedate inmóvil y en silencio", cargar_arte())
    assert c == {1: [5], 2: [2, 3], 3: [1, 1, 3], 4: [1, 1, 1, 2], 5: [1] * 5} or c[2] == [2, 3]
    assert all(sum(v) == 5 and len(v) == k for k, v in c.items())
    assert titulo.cortes_a_mano("Uno", cargar_arte()) == {1: [1]}


def test_acomodar_lo_deja_donde_se_puso(tmp_path):  # Spec-950 D3, D4 y D6
    th = _tanda(tmp_path)
    titulo.poner(th, tmp_path)
    t = th.last_batch.titles[0]
    otra = next(i.template for i in th.last_batch.images if i.template != t.template)
    como = dict(template=otra, lines=[2, 2], px=60, x=820, y=100)  # encima de la figura
    assert titulo.acomodar(th, tmp_path, t.design, **como)
    assert (t.template, t.lines, t.px, t.x, t.y) == (otra, [2, 2], 60, 820, 100)
    a = cargar_arte()
    foto = Image.open(tmp_path / f"tanda_1/{otra}.jpg").convert("RGB")
    cambio = ImageChops.difference(foto, titulo.dibujar(foto, t, a)).getbbox()
    assert cambio[0] >= 820 - titulo.AIRE and cambio[1] >= 100 - titulo.AIRE
    # los colores no lo mueven
    th.input.title_color = "naranja"
    titulo.redibujar(th, tmp_path)
    assert (t.x, t.y, t.color) == (820, 100, "naranja")
    # fuera del cuadro vuelve al borde; lo que no puede ser, no
    assert titulo.acomodar(th, tmp_path, t.design, **{**como, "x": 9000, "y": -50})
    assert t.x < 1280 and t.y == 0
    for mal in ({"template": "otra"}, {"lines": [2, 1]}, {"lines": [4, 0]}, {"px": 900}):
        assert not titulo.acomodar(th, tmp_path, t.design, **{**como, **mal})
    assert not titulo.acomodar(th, tmp_path, "otro", **como)


def test_el_acento_que_propone_y_el_que_elige_yael():  # D7
    a = cargar_arte()
    assert titulo.acento(ThumbnailInput(title_text="No abras la puerta"), a) == [3]
    assert titulo.acento(ThumbnailInput(title_text="Algo que no es para mi"), a) == [3]
    elige = ThumbnailInput(title_text="No abras la puerta", title_accent=[0, 1, 9])
    assert titulo.acento(elige, a) == [0, 1]
    assert titulo.acento(ThumbnailInput(title_text="No abras", title_accent=[]), a) == []


def test_el_color_naranja_en_halloween_rojo_en_el_resto_o_el_que_elige():  # D7
    a = cargar_arte()
    assert titulo.color(ThumbnailInput(tone="halloween"), a) == "naranja"
    assert titulo.color(ThumbnailInput(tone="gris_azul"), a) == "rojo"
    assert titulo.color(ThumbnailInput(tone="halloween", title_color="rojo"), a) == "rojo"


def test_el_color_va_solo_en_las_palabras_de_acento(tmp_path):
    a = cargar_arte()
    th = _tanda(tmp_path, title_accent=[])
    titulo.poner(th, tmp_path)
    t = th.last_batch.titles[0]
    base = Image.open(tmp_path / f"tanda_1/{t.template}.jpg")
    blanca = titulo.dibujar(base, t, a)
    t.accent = [3]
    roja = titulo.dibujar(base, t, a)
    cambio = ImageChops.difference(blanca, roja).getbbox()
    assert cambio and cambio[1] > t.y + 20  # «PUERTA» está en el último renglón
    assert (226, 32, 24) in {c for _, c in roja.getcolors(1 << 24)}
    assert (226, 32, 24) not in {c for _, c in blanca.getcolors(1 << 24)}


def test_probar_otro_lugar_se_mueve_y_da_la_vuelta(tmp_path):  # D4
    th = _tanda(tmp_path, texto="No abras")
    titulo.poner(th, tmp_path)
    t = next(x for x in th.last_batch.titles if x.design == "sobrio")
    visto = [(t.x, t.y)]
    for _ in range(cargar_arte().titulo.lugares):
        assert titulo.otro_lugar(th, tmp_path, "sobrio")
        if (t.x, t.y) == visto[0]:
            break
        visto.append((t.x, t.y))
    assert len(visto) >= 2 and (t.x, t.y) == visto[0]
    assert not titulo.otro_lugar(th, tmp_path, "otro")


def test_redibujar_toma_el_color_nuevo_en_el_mismo_lugar(tmp_path):
    th = _tanda(tmp_path)
    titulo.poner(th, tmp_path)
    antes = [(t.x, t.y, t.color) for t in th.last_batch.titles]
    th.input.title_color = "naranja"
    titulo.redibujar(th, tmp_path)
    assert [(t.x, t.y) for t in th.last_batch.titles] == [x[:2] for x in antes]
    assert {t.color for t in th.last_batch.titles} == {"naranja"}
    th.input.title_text, th.input.title_color = "Otra frase", "rojo"
    titulo.redibujar(th, tmp_path)  # el puesto es otro texto: queda como estaba
    assert {t.color for t in th.last_batch.titles} == {"naranja"}


def test_las_tildes_de_las_mayusculas_se_dibujan():
    a = cargar_arte()
    d = a.titulo.disenos["grande"]
    con = titulo.bloque(["ÉL"], [1], 100, d, a)[0]
    sin = titulo.bloque(["EL"], [1], 100, d, a)[0]
    assert con.height > sin.height


def test_un_color_que_no_existe_no_carga():
    datos = cargar_arte().model_dump()
    datos["titulo"]["por_defecto"] = "verde"
    with pytest.raises(ValueError):
        Arte.model_validate(datos)
