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


def test_si_no_entra_no_lo_pone(tmp_path):
    th = _tanda(tmp_path, caja=(60, 0, 1220, 720))
    assert not titulo.poner(th, tmp_path)
    assert th.last_batch.titles == [] and th.last_batch.title_tried == "No abras la puerta"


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
