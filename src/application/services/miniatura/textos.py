"""Lo que escribe la IA para la miniatura (Spec-790 T3.3, Spec-890). Solo texto: las imágenes las
hacen los modelos locales (Spec-820 D1).

- `separar`: de lo que escribió la autora, cómo es la figura y qué hace (en inglés y en positivo:
  los modelos de imagen dibujan todo lo que se nombra, D27) y, mirando el boceto del lugar, desde
  dónde se ve y qué hay (sin luz ni niebla: la luz la elige la autora, D4).
- `leer_escena` (Spec-960 D8): lee todo junto, también la historia, y dice qué escena entendió, qué
  da miedo, el ambiente y dos tomas propias.
- `nombrar` y `elegir`: qué tapa a la figura (P1, ronda 4). La IA nombra las cosas del lugar, SAM 3
  las recorta y la IA elige, en una lámina numerada, las que quedan delante según su texto.
"""

import io
from pathlib import Path

from PIL import Image, ImageOps
from pydantic import BaseModel

from src.application.services.authoring.structured_llm import generate_structured
from src.application.services.miniatura.arte import texto
from src.domain.interfaces import ImagenEntrada, LLMProvider
from src.domain.thumbnail import ImageTexts, Scene, Shot, ThumbnailInput

ROLE = "miniatura"
# Lado mayor de una imagen para la IA: alcanza para ver el trazo y queda lejos de los topes de
# las API (Claude reduce a ~1 568 px y no acepta más de 5 MB por imagen).
LADO_MAX = 1536
# De la historia, hasta acá: alcanza para entender la escena
HISTORIA_MAX = 6000


class _Salida(BaseModel):
    personaje: str
    accion: str


class _Lugar(BaseModel):
    lugar: str


class _Cosas(BaseModel):
    cosas: list[str]


class _Elegidas(BaseModel):
    tapan: list[int]


class _Toma(BaseModel):
    nombre: str
    pedido: str


class _Escena(BaseModel):
    entendi: str
    miedo: str
    ambiente: str
    toma_1: _Toma
    toma_2: _Toma


def _accion(i: ThumbnailInput) -> str:
    return i.figure_action.strip() or "-"


def _una_linea(s: str) -> str:
    return " ".join(s.split())


def pedido(i: ThumbnailInput) -> str:
    return texto(
        "ia_pedido", personaje=i.figure_description, accion=_accion(i), lugar=i.place_description
    )


def boceto_para_la_ia(ruta: Path) -> ImagenEntrada:
    """La imagen en JPG, con el lado mayor en `LADO_MAX` como mucho."""
    with Image.open(ruta) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            fondo = Image.new("RGB", im.size, "white")  # el papel, si el PNG trae transparencia
            fondo.paste(im.convert("RGBA"), mask=im.convert("RGBA").getchannel("A"))
            im = fondo
        im = im.convert("RGB")
        im.thumbnail((LADO_MAX, LADO_MAX))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90)
    return ImagenEntrada(data=buf.getvalue(), media_type="image/jpeg")


async def separar(
    llm: LLMProvider, i: ThumbnailInput, input_hash: str, bocetos: list[Path]
) -> ImageTexts:
    """La figura y lo que hace (mirando los dos bocetos) y el lugar (mirando el suyo)."""
    r, _ = await generate_structured(
        llm,
        role=ROLE,
        prompt=pedido(i),
        system_prompt=texto("ia_sistema"),
        output=_Salida,
        images=[boceto_para_la_ia(b) for b in bocetos],
    )
    lugar, _ = await generate_structured(
        llm,
        role=ROLE,
        prompt=texto("ia_lugar", lugar=i.place_description),
        system_prompt="",
        output=_Lugar,
        images=[boceto_para_la_ia(bocetos[1])],
    )
    return ImageTexts(
        personaje=_una_linea(r.personaje),
        accion=_una_linea(r.accion),
        lugar=_una_linea(lugar.lugar),
        input_hash=input_hash,
    )


def pedido_de_escena(i: ThumbnailInput, luz: str, historia: str) -> str:
    return texto(
        "ia_escena_pedido",
        escena=i.scene_text.strip() or "-",
        personaje=i.figure_description,
        accion=_accion(i),
        lugar=i.place_description,
        luz=luz,
        historia=historia.strip()[:HISTORIA_MAX] or "-",
    )


async def leer_escena(
    llm: LLMProvider,
    i: ThumbnailInput,
    luz: str,
    historia: str,
    input_hash: str,
    bocetos: list[Path],
) -> Scene:
    r, _ = await generate_structured(
        llm,
        role=ROLE,
        prompt=pedido_de_escena(i, luz, historia),
        system_prompt=texto("ia_escena"),
        output=_Escena,
        images=[boceto_para_la_ia(b) for b in bocetos],
    )
    return Scene(
        entendi=_una_linea(r.entendi),
        miedo=_una_linea(r.miedo),
        ambiente=_una_linea(r.ambiente),
        tomas=[
            Shot(nombre=_una_linea(t.nombre), pedido=_una_linea(t.pedido))
            for t in (r.toma_1, r.toma_2)
        ],
        input_hash=input_hash,
    )


async def nombrar(
    llm: LLMProvider, i: ThumbnailInput, boceto_lugar: Path, cuantas: int
) -> list[str]:
    """Las cosas grandes del boceto del lugar, con un nombre corto en inglés para SAM 3."""
    r, _ = await generate_structured(
        llm,
        role=ROLE,
        prompt=texto("ia_nombrar", lugar=i.place_description),
        system_prompt="",
        output=_Cosas,
        images=[boceto_para_la_ia(boceto_lugar)],
    )
    vistas: list[str] = []
    for c in (_una_linea(c) for c in r.cosas):
        if c and c.lower() not in (v.lower() for v in vistas):
            vistas.append(c)
    return vistas[:cuantas]


async def elegir(
    llm: LLMProvider, i: ThumbnailInput, cosas: list[str], lamina: Path, entera: Path
) -> list[int]:
    """Una vuelta: los números de las cosas que quedan delante de la figura según su texto."""
    r, _ = await generate_structured(
        llm,
        role=ROLE,
        prompt=texto(
            "ia_elegir_tapa",
            cosas="; ".join(f"{k + 1}: {c}" for k, c in enumerate(cosas)),
            como_es=i.figure_description,
            accion=_accion(i),
            lugar=i.place_description,
        ),
        system_prompt="",
        output=_Elegidas,
        images=[boceto_para_la_ia(lamina), boceto_para_la_ia(entera)],
    )
    return sorted(set(r.tapan))


def que_la_tapa(txt: ImageTexts) -> str:
    """Spec-960 D14: lo que la IA eligió como delante de la figura, dicho en el pedido de la foto
    (antes solo se recortaba del dibujo y el modelo no sabía que estaba medio oculta)."""
    cosas = [txt.cosas[k - 1] for k in txt.tapan if 0 < k <= len(txt.cosas)]
    return texto("oculto", cosas=", ".join(dict.fromkeys(cosas))) if cosas else ""


def _pedido(paso: str, txt: ImageTexts, luz: str, ambiente: str, **mas: str) -> str:
    return _una_linea(
        texto(
            paso,
            lugar=txt.lugar,
            luz=luz,
            ambiente=ambiente,
            personaje=txt.personaje,
            oculto=que_la_tapa(txt),
            **mas,
        )
    )


def pedido_de_foto(txt: ImageTexts, luz: str, ambiente: str = "") -> str:
    """El pedido de la foto (Klein): el lugar y la acción de la IA, la luz que eligió la autora, lo
    que tapa a la figura y el ambiente de la escena (Spec-960)."""
    return _pedido("foto_klein", txt, luz, ambiente, accion=txt.accion)


def pedido_de_libre(txt: ImageTexts, luz: str, fondo: str, ambiente: str, encuadre: str) -> str:
    """Spec-960 D10: parte de su dibujo, con otro encuadre y la luz detrás, como en el canal."""
    return _pedido(
        "foto_libre", txt, luz, ambiente, accion=txt.accion, fondo=fondo, encuadre=encuadre
    )


def pedido_de_toma(txt: ImageTexts, luz: str, ambiente: str, toma: str) -> str:
    """Spec-960 D10: la mirada propia de la IA, sin copiar su composición."""
    return _pedido("foto_toma", txt, luz, ambiente, toma=toma)
