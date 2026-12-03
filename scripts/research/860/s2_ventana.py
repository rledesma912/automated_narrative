"""Spec-860 S2: la B en un interior: los bancos salen de la ventana, caen por el alféizar y se van
perdiendo en el piso. Sin GPU (fotos de S0). La caja de la ventana va a mano (en el sitio: la de
`ubicar`, Spec-840 D18)."""
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

AQUI = Path(__file__).parent
f = (AQUI / "s1_niebla.py").read_text().replace("asyncio.run(main())", "")
# las funciones de s1 se buscan entre sí: un solo espacio de nombres
g = {"__file__": str(AQUI / "s1_niebla.py"), "__name__": "s1"}
exec(compile(f, "s1", "exec"), g)
A, S, im_, ns, ruido = g["A"], g["S"], g["im_"], g["ns"], g["ruido"]


def textura(tam, sem):
    n = Image.new("L", tam)
    for celda, peso in ((150, 0.5), (75, 0.28), (36, 0.14), (16, 0.08)):
        n = ImageChops.add(n, ruido(tam, celda, sem + celda, 1.9).point(lambda v, p=peso: round(v * p)))
    return n.point(lambda v: min(255, max(0, round((v - 85) * 2.6))))


def de_ventana(tam, caja, sem):
    w, h = tam
    x0, y0, x1, y1 = caja[0] * w, caja[1] * h, caja[2] * w, caja[3] * h
    d = Image.new("L", tam)
    p = ImageDraw.Draw(d)
    p.rectangle((x0, y0, x1, y1), fill=150)  # afuera: se ve por el vidrio
    ancho = x1 - x0
    # el derrame: del alféizar al piso, abriéndose hacia el cuarto
    p.polygon([(x0, y1 - 0.1 * h), (x1 + 0.12 * ancho, y1 - 0.18 * h),
               (x1 + 0.8 * ancho, h), (x0 - 0.3 * ancho, h)], fill=235)
    # y el piso, cada vez más tenue
    for k in range(14):
        e = x1 + ancho * (0.5 + 0.13 * k)
        p.polygon([(x1, h * (0.78 + 0.012 * k)), (e, h * (0.84 + 0.008 * k)), (e + 40, h), (x1, h)],
                  fill=max(30, 215 - 13 * k) if k == 0 else None, outline=None)
    piso = Image.new("L", tam)
    q = ImageDraw.Draw(piso)
    for x in range(round(x0), w):
        v = max(0, 1 - max(0, x - x1) / (2.4 * ancho))
        q.line((x, h * 0.80, x, h), fill=round(190 * v))
    d = ImageChops.lighter(d, piso).filter(ImageFilter.GaussianBlur(45))
    t = textura(tam, sem).point(lambda v: 60 + round(v * 0.76))
    return ImageChops.multiply(d, t)


caja = (0.07, 0.0, 0.30, 0.72)
for clave, s in (("fiel", 22), ("fiel_foto", 11)):
    n = f"monte_g110_{clave}_s{s}"
    foto = im_.lienzo(Image.open(S / f"{n}_foto.png").convert("RGB"), A)
    comp = Image.open(S / f"{n}_comp.png").convert("RGB")
    alfa = im_.lienzo_rgba(Image.open("data/dev/miniaturas/7c1518a2-4091-467a-8837-5b645e00000d/piezas/personaje.png"), A).getchannel("A")
    fig = im_.figura_o_composicion(Image.open(S / f"{n}_fig.png").convert("L").resize(foto.size), alfa, A)
    k, im = 1.0, foto
    while ns["medir"](im)["media"] < 28 and k < 2.2:
        k += 0.05
        im = foto.point(lambda v: min(255, round(v * k)))
    a = A.model_copy(deep=True)
    a.luz.despegar.color = [round(v * 0.45) for v in A.luz.despegar.color]
    im = im_.sin_calidos_afuera(im_.mate(im_.despegar(im, fig, a), fig, A), fig)
    m = de_ventana(foto.size, caja, 7)
    duro = fig.point(lambda v: 255 if v > 128 else 0).filter(ImageFilter.GaussianBlur(2))
    fino = ImageChops.multiply(m, duro).point(lambda v: round(v * 0.12))  # un velo, sin borrarla
    m = ImageChops.lighter(ImageChops.multiply(m, ImageOps.invert(duro)), fino)
    im = Image.composite(Image.new("RGB", im.size, (150, 156, 162)), im, m.point(lambda v: round(v * 0.85)))
    out = im_.colorear_en_su_lugar(im, fig, foto, comp, "desaturado", "gris_azul", True, True, A)
    out.save(S / f"v_monte_{clave}.jpg", quality=90)
    print(clave, ns["medir"](out))
