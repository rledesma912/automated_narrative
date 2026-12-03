# ruff: noqa: N803, N806  (spike)
"""Spec-840 S2d: «Parecida» por el MISMO flujo que «Como la dibujaste» (las fieles del tablero).

La escena que reimaginó Qwen (`salidas/s2/<k>_qwen.png`) se usa como un boceto nuevo:
  1. la criatura recortada → el paso de foto del personaje (Z-Image img2img, `cambio_foto` y
     `fotografiar_personaje.md`, como `Arnes.personaje`) → recortar → la pieza;
  2. la IA (rol `miniatura`) escribe el prompt de la foto mirando el boceto de Yael y la escena,
     con «¿Qué está haciendo?» (los borradores de S1);
  3. la composición con la luz de la 820 (`componer_con_luz`);
  4. la guía = las líneas limpias de la escena + el contorno de la criatura (como sus bocetos);
  5. `foto_controlnet` en respeta (con el reintento de los ojos) → controlar → recortar →
     despegar → mate → devolver ojos → las luces cálidas solo en la criatura → el azul (D8).

Uso: set -a; . ./.env; set +a; PYTHONPATH=.:scripts/research/840 COMFY_URL=http://localhost:8188 \
       uv run python scripts/research/840/s2d_parecida_definitiva.py
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import s1_que_hace as s1  # aplica los borradores de los prompts de la IA
from PIL import Image, ImageChops, ImageFilter, ImageOps
from pydantic import create_model
from s2_parecida import sin_calidos_afuera

from src.application.services.authoring.structured_llm import generate_structured
from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura import textos as t_
from src.application.services.miniatura.arte import CONFIG, prompt
from src.application.services.miniatura.arte import arte as cargar_arte
from src.infrastructure.adapters.comfy.client import ComfyClient
from src.infrastructure.factories import LLMFactory

AQUI = Path(__file__).parent
S2 = AQUI / "salidas" / "s2"
SALIDA = AQUI / "salidas" / "s2d"
CARPETA = s1.CARPETA
AZUL = ([[0, 8, 14], [52, 86, 108], [196, 226, 240]], 1.0)  # D8
TOMAS = ["angulo_s1", "angulo_s2", "pose_s1", "pose_s2"]


def guia_limpia(escena: Image.Image, fig: Image.Image) -> Image.Image:
    """Las líneas grandes de la escena (achicada y suavizada: sin texturas) sin lo que tapa la
    criatura, más el contorno de la criatura: como la guía de los bocetos de Yael."""
    chica = escena.convert("L").resize((427, 240), Image.Resampling.LANCZOS)
    chica = ImageOps.autocontrast(chica, cutoff=1).filter(ImageFilter.GaussianBlur(1.6))
    b = ImageOps.autocontrast(chica.filter(ImageFilter.FIND_EDGES), cutoff=1)
    b = b.point(lambda v: 255 if v > 110 else 0).crop((2, 2, 425, 238)).resize(escena.size)
    b = b.point(lambda v: 255 if v > 100 else 0)
    lleno = fig.point(lambda v: 255 if v > 128 else 0).filter(ImageFilter.MaxFilter(9))
    b = ImageChops.subtract(b, lleno)
    borde = ImageChops.subtract(lleno.filter(ImageFilter.MaxFilter(5)), lleno)
    return ImageChops.lighter(b, borde).convert("RGB")


async def prompt_de_la_ia(llm, escena_png: Path, relacion: str) -> tuple[str, str]:
    datos = json.loads((AQUI / "respaldo_tanda1.json").read_text(encoding="utf-8"))
    refs = t_.referencias(CONFIG / "referencias")
    bocetos = [CARPETA / "bocetos" / "personaje.png", escena_png]
    salida = create_model("_Toma", fiel=(s1._Foto, ...))
    f, _ = await generate_structured(
        llm,
        role=t_.ROLE,
        prompt=s1.texto(
            "ia_foto_pedido",
            personaje=datos["input"]["figure_description"],
            accion=s1.ACCION.replace("de la izquierda", "").replace("  ", " "),
            lugar=s1.LUGAR,
            relacion=relacion,
            plantillas="fiel",
        ),
        system_prompt=s1.texto("ia_foto_sistema"),
        output=salida,
        images=[t_.boceto_para_la_ia(p) for p in [*bocetos, *refs]],
    )
    return " ".join(f.fiel.prompt.split()), f.fiel.luz


async def main() -> None:
    A = cargar_arte()
    SALIDA.mkdir(parents=True, exist_ok=True)
    textos = json.loads((AQUI / "salidas" / "s1" / "textos.json").read_text(encoding="utf-8"))
    desc_personaje = textos["textos"]["personaje"]
    relacion = textos["textos"]["relacion"]
    llm = LLMFactory.get_provider()
    comfy = ComfyClient()
    informe = {}
    for k, clave in enumerate(TOMAS):
        t0 = time.monotonic()
        semilla = 84000 + 31 * k
        escena = im_.lienzo(Image.open(S2 / f"{clave}_qwen.png"), A)
        escena_png = SALIDA / f"{clave}_escena.png"
        escena.save(escena_png)
        m0 = Image.open(S2 / f"{clave}_m.png").convert("L").resize(escena.size)

        # 1. la criatura «fotografiada», como la pieza del personaje
        gris = Image.new("RGB", escena.size, (128, 128, 128))
        sola = Image.composite(escena, gris, m0)
        sola_png = SALIDA / f"{clave}_criatura_qwen.png"
        sola.save(sola_png)
        cruda = await comfy.correr(
            "foto_img2img",
            {
                "prompt": prompt("fotografiar_personaje", desc_personaje),
                "semilla": semilla,
                "cambio": A.personaje.cambio_foto,
            },
            {"imagen": sola_png},
            SALIDA / f"{clave}_criatura_cruda.png",
        )
        mc = await comfy.correr(
            "recortar", {}, {"imagen": cruda}, SALIDA / f"{clave}_criatura_m.png"
        )
        pieza = im_.con_alfa(Image.open(cruda), Image.open(mc))
        pieza = ImageOps.fit(pieza.convert("RGBA"), escena.size, Image.Resampling.LANCZOS)
        alfa = pieza.getchannel("A")

        # 2. el prompt de la IA
        p, luz = await prompt_de_la_ia(llm, escena_png, relacion)
        (SALIDA / f"{clave}_prompt.txt").write_text(p, encoding="utf-8")

        # 3–4. la composición con la luz y la guía
        comp = im_.componer_con_luz(escena, pieza, (0, 0), alfa, A)
        comp_png, guia_png = SALIDA / f"{clave}_comp.png", SALIDA / f"{clave}_guia.png"
        comp.save(comp_png)
        guia_limpia(escena, alfa).save(guia_png)

        # 5. la foto y el final, como en `Arnes.armar` (modo respeta)
        m = A.modos["respeta"]
        for intento in range(2):
            foto = await comfy.correr(
                "foto_controlnet",
                {
                    "prompt": p,
                    "semilla": semilla + 1000 * intento,
                    "cambio": m.cambio,
                    "fuerza": m.fuerza,
                },
                {"imagen": comp_png, "guia": guia_png},
                SALIDA / f"{clave}_foto.png",
            )
            if intento or im_.contar_ojos(Image.open(foto)) < 4:
                break
        control = im_.controlar_luz(Image.open(foto).convert("RGB"), A)
        control_png = SALIDA / f"{clave}_control.png"
        control.save(control_png)
        mf = await comfy.correr(
            "recortar", {}, {"imagen": control_png}, SALIDA / f"{clave}_figura.png"
        )
        fig = Image.open(mf).convert("L").resize(control.size)
        final = im_.mate(im_.despegar(control, fig, A), fig, A)
        final = im_.devolver_ojos(final, comp, fig, A)
        final = sin_calidos_afuera(final, fig)
        final.save(SALIDA / f"{clave}_sin_color.png")
        jpg = SALIDA / f"{clave}.jpg"
        im_.entonar(im_.desaturar(final, A.color.tope_desaturado), *AZUL).save(jpg, quality=90)
        informe[clave] = {
            "segundos": round(time.monotonic() - t0, 1),
            "ojos": im_.contar_ojos(Image.open(jpg)),
            "luz": im_.medir_luz(Image.open(jpg)),
            "luz_ia": luz,
        }
        print(clave, json.dumps(informe[clave], ensure_ascii=False), flush=True)
    await comfy.liberar()
    (SALIDA / "informe.json").write_text(json.dumps(informe, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
