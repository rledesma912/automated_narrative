"""Lo que escribe la IA para la miniatura (Spec-790 T3.3, Spec-890). Solo texto: las imágenes las
hacen los modelos locales (Spec-820 D1).

- `separar`: de lo que escribió la autora, cómo es la figura y qué hace (en inglés y en positivo:
  los modelos de imagen dibujan todo lo que se nombra, D27) y, mirando el boceto del lugar, desde
  dónde se ve y qué hay (sin luz ni niebla: la luz la elige la autora, D4).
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
from src.domain.thumbnail import ImageTexts, ThumbnailInput

ROLE = "miniatura"
# Lado mayor de una imagen para la IA: alcanza para ver el trazo y queda lejos de los topes de
# las API (Claude reduce a ~1 568 px y no acepta más de 5 MB por imagen).
LADO_MAX = 1536


class _Salida(BaseModel):
    personaje: str
    accion: str


class _Lugar(BaseModel):
    lugar: str


class _Cosas(BaseModel):
    cosas: list[str]


class _Elegidas(BaseModel):
    tapan: list[int]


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


def pedido_de_foto(txt: ImageTexts, luz: str) -> str:
    """El pedido de la foto (Klein): el lugar y la acción de la IA, la luz que eligió la autora."""
    return _una_linea(
        texto("foto_klein", lugar=txt.lugar, luz=luz, accion=txt.accion, personaje=txt.personaje)
    )
