# ruff: noqa: N803, N806  (spike)
"""Spec-840 S0 (T1): «Como la dibujaste», solo con Python + la foto única de la 820.

La figura va donde la dibujó Yael (sin plantilla, sin espejo). Dos anclajes:
  (a) boceto:  la pieza recortada, escalada al alto de la caja del boceto y centrada en ella;
  (b) mascara: la pieza tal como salió (Qwen ya respeta la posición), llevada al lienzo igual
               que el escenario.
Cada uno en «respeta» y «reinterpreta» → 4 imágenes, con los prompts de la tanda 1
(A_izq: la figura a la izquierda). Las piezas se reusan: solo corre `foto_controlnet` y
`recortar`.

Uso (en el host, con ComfyUI):
  set -a; . ./.env; set +a; PYTHONPATH=. COMFY_URL=http://localhost:8188 \
    uv run python scripts/research/840/s0_como_la_dibujaste.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).parent))
from superponer import caja_de_mascara, caja_del_boceto, desvio, hoja  # noqa: E402

from src.application.services.miniatura import imagen as im_  # noqa: E402
from src.application.services.miniatura.arte import arte as cargar_arte  # noqa: E402
from src.infrastructure.adapters.comfy.client import ComfyClient  # noqa: E402

ID = "7c1518a2-4091-467a-8837-5b645e00000d"
CARPETA = Path(f"data/dev/miniaturas/{ID}")
SALIDA = Path(__file__).parent / "salidas" / "s0"
SEMILLA = 738159  # la de la tanda 1


def en_lienzo_rgba(im: Image.Image, A) -> Image.Image:
    """Como `imagen.lienzo`, pero conserva el alfa (mismo encuadre que el escenario)."""
    return ImageOps.fit(
        im.convert("RGBA"), (A.lienzo.ancho, A.lienzo.alto), Image.Resampling.LANCZOS
    )


def guia_bocetos(boceto_fig: Image.Image, boceto_esc: Image.Image, A) -> Image.Image:
    """S0c: la guía = sus dos bocetos juntos, como líneas (scribble): las del escenario, sin lo
    que tapa la criatura, más el contorno y las líneas de la criatura."""
    from PIL import ImageChops, ImageFilter
    from superponer import figura_del_boceto

    tam = (A.lienzo.ancho, A.lienzo.alto)
    esc = im_.scribble(boceto_esc.convert("RGB").resize(tam)).convert("L")
    fig = figura_del_boceto(boceto_fig).resize(tam)
    lleno = fig.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
    esc = ImageChops.subtract(esc, lleno)  # lo que está detrás de la criatura no se ve
    borde = ImageChops.subtract(lleno.filter(ImageFilter.MaxFilter(5)), lleno)
    internas = im_.scribble(boceto_fig.convert("RGB").resize(tam)).convert("L")
    internas = ImageChops.multiply(ImageOps.invert(internas), lleno)  # las líneas grises de adentro
    internas = internas.point(lambda v: 255 if v > 140 else 0)
    return ImageChops.lighter(ImageChops.lighter(esc, borde), internas).convert("RGB")


def anclar(
    fig: Image.Image, boceto: Image.Image, como: str, A
) -> tuple[Image.Image, tuple[int, int]]:
    if como == "mascara":
        return en_lienzo_rgba(fig, A), (0, 0)
    # (a) la caja del boceto, llevada al lienzo
    sx, sy = A.lienzo.ancho / boceto.width, A.lienzo.alto / boceto.height
    x0, y0, x1, y1 = caja_del_boceto(boceto)
    x0, x1, y0, y1 = x0 * sx, x1 * sx, y0 * sy, y1 * sy
    f = im_.figura_recortada(fig, 1.0)
    escala = (y1 - y0) / f.height
    f = f.resize((round(f.width * escala), round(f.height * escala)), Image.Resampling.LANCZOS)
    return f, (round((x0 + x1) / 2 - f.width / 2), round(y0))


async def main() -> None:
    import os

    A = cargar_arte()
    SALIDA.mkdir(parents=True, exist_ok=True)
    datos = json.loads((Path(__file__).parent / "respaldo_tanda1.json").read_text(encoding="utf-8"))
    prompt_foto = datos["texts"]["fotos"]["A_izq"]
    if os.environ.get("PROMPT"):  # S1: un prompt de foto escrito a mano (borrador)
        prompt_foto = Path(os.environ["PROMPT"]).read_text(encoding="utf-8").strip()
    i = datos["input"]
    tono = A.tono_valido(i["tone"], i["place_description"])
    boceto = Image.open(CARPETA / "bocetos" / "personaje.png")
    figura = Image.open(CARPETA / "piezas" / "personaje.png").convert("RGBA")
    fondo = im_.lienzo(Image.open(CARPETA / "piezas" / "escenario.png"), A)  # sin espejo
    comfy = ComfyClient()
    ref = caja_del_boceto(boceto)
    informe = {}
    import os

    # S0b: «boceto:respeta:0.45,boceto:respeta:0.35» = anclaje:modo:cambio (cambio opcional)
    corridas = [
        c.split(":")
        for c in os.environ.get(
            "CORRIDAS", "boceto:respeta,boceto:reinterpreta,mascara:respeta,mascara:reinterpreta"
        ).split(",")
    ]
    for k, corrida in enumerate(corridas):
        como, modo = corrida[0], corrida[1]
        cambio = float(corrida[2]) if len(corrida) > 2 else A.modos[modo].cambio
        clave = f"{como}_{modo}" + (f"_{corrida[2]}" if len(corrida) > 2 else "")
        clave += "_guiabocetos" if os.environ.get("GUIA") == "bocetos" else ""
        clave += "_recorte" if os.environ.get("RECORTE") == "boceto" else ""
        clave += "_" + Path(os.environ["PROMPT"]).stem if os.environ.get("PROMPT") else ""
        t0 = time.monotonic()
        f, pos = anclar(figura, boceto, como, A)
        alfa = im_.alfa_en_cuadro(f, pos, A)
        if os.environ.get("RECORTE") == "boceto":
            # solo lo que ella dibujó: la silueta del boceto (un poco más ancha, por el pelo)
            # corta lo que inventó la pieza (la pierna)
            from PIL import ImageChops, ImageFilter
            from superponer import figura_del_boceto

            sil = figura_del_boceto(boceto).resize(alfa.size)
            sil = sil.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
            sil = sil.filter(ImageFilter.MaxFilter(21)).filter(ImageFilter.GaussianBlur(4))
            alfa = ImageChops.multiply(alfa, sil)
            lienzo_f = Image.new("RGBA", alfa.size)
            lienzo_f.paste(f, pos)
            lienzo_f.putalpha(alfa)
            f, pos = lienzo_f, (0, 0)
        comp = im_.componer_con_luz(fondo, f, pos, alfa, A)
        comp_png, guia_png = SALIDA / f"{clave}_comp.png", SALIDA / f"{clave}_guia.png"
        comp.save(comp_png)
        if os.environ.get("GUIA") == "bocetos":
            guia_bocetos(boceto, Image.open(CARPETA / "bocetos" / "escenario.png"), A).save(
                guia_png
            )
        else:
            im_.profundidad(comp, alfa, A).save(guia_png)
        m = A.modos[modo]
        for intento in range(2):
            foto = await comfy.correr(
                "foto_controlnet",
                {
                    "prompt": prompt_foto,
                    "semilla": SEMILLA + k + 1000 * intento,
                    "cambio": cambio,
                    "fuerza": m.fuerza,
                },
                {"imagen": comp_png, "guia": guia_png},
                SALIDA / f"{clave}_foto.png",
            )
            ojos = im_.contar_ojos(Image.open(foto))
            if intento or ojos < 4:
                break
        control = im_.controlar_luz(Image.open(foto).convert("RGB"), A)
        control_png = SALIDA / f"{clave}_control.png"
        control.save(control_png)
        mascara = await comfy.correr(
            "recortar", {}, {"imagen": control_png}, SALIDA / f"{clave}_figura.png"
        )
        figura_foto = Image.open(mascara).convert("L").resize(control.size)
        final = im_.mate(im_.despegar(control, figura_foto, A), figura_foto, A)
        if modo == "respeta":
            final = im_.devolver_ojos(final, comp, figura_foto, A)
        final.save(SALIDA / f"{clave}_sin_color.png")
        jpg = SALIDA / f"{clave}.jpg"
        im_.colorear(final, figura_foto, i["color"], tono, A).save(
            jpg, quality=A.lienzo.calidad_jpg
        )
        hoja(Image.open(jpg), boceto).save(SALIDA / f"{clave}_hoja.jpg", quality=90)
        caja_comp = caja_de_mascara(alfa)
        caja_foto = caja_de_mascara(figura_foto)
        informe[clave] = {
            "segundos": round(time.monotonic() - t0, 1),
            "luz": im_.medir_luz(Image.open(jpg)),
            "ojos": ojos,
            "caja_boceto": ref,
            "caja_composicion": caja_comp,
            "caja_foto": caja_foto,
            "desvio_composicion": desvio(caja_comp, ref, (1280, 720)) if caja_comp else None,
            "desvio_foto": desvio(caja_foto, ref, (1280, 720)) if caja_foto else None,
        }
        print(clave, json.dumps(informe[clave]), flush=True)
    await comfy.liberar()
    (SALIDA / f"informe_{os.environ.get('GUIA', 'prof')}_{len(corridas)}.json").write_text(
        json.dumps(informe, indent=1), encoding="utf-8"
    )


if __name__ == "__main__":
    asyncio.run(main())
