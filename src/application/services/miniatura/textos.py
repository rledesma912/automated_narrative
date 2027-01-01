"""Lo que escribe la IA para la miniatura (Spec-790 T3.3, Spec-970). Solo texto: las imágenes las
hacen los modelos locales (Spec-820 D1).

- `describir`: cómo es la figura, de «Cómo es» y de su boceto (en inglés y en positivo: los modelos
  de imagen dibujan todo lo que se nombra, D27). Va aparte para que la figura terminada no se
  rehaga cuando cambia lo demás.
- `leer_escena`: lee todo junto, también la historia, y devuelve qué escena entendió, qué hace, cómo
  es el lugar, la ficha para armar el mockup (Spec-970 D1) y los avisos (D3).
"""

import io
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps
from pydantic import BaseModel

from src.application.services.authoring.structured_llm import generate_structured
from src.application.services.miniatura.arte import texto
from src.domain.interfaces import ImagenEntrada, LLMProvider
from src.domain.thumbnail import Aviso, Ficha, ImageTexts, Scene, ThumbnailInput
from src.messages import message

ROLE = "miniatura"
# Lado mayor de una imagen para la IA: alcanza para ver el trazo y queda lejos de los topes de
# las API (Claude reduce a ~1 568 px y no acepta más de 5 MB por imagen).
LADO_MAX = 1536
# De la historia, hasta acá: alcanza para entender la escena
HISTORIA_MAX = 6000
AVISOS_MAX = 3


class _Personaje(BaseModel):
    personaje: str


class _Ficha(BaseModel):
    como: Literal["suelta", "abertura", "detras"]
    tapa: str
    tapa_vertical: bool
    lado: Literal["izq", "centro", "der"]
    distancia: Literal["cerca", "media", "lejos"]
    cabeza: list[str]
    mano: str
    brazo: str
    manos: int
    sombra: bool
    niebla: bool
    libre: str


class _Aviso(BaseModel):
    tipo: Literal["manos", "lo_que_tapa", "luz", "se_tapa", "aspecto"]
    texto: str


class _Escena(BaseModel):
    entendi: str
    miedo: str
    accion: str
    lugar: str
    ficha: _Ficha
    avisos: list[_Aviso]


def _una_linea(s: str) -> str:
    return " ".join(s.split())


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


async def describir(
    llm: LLMProvider, i: ThumbnailInput, input_hash: str, boceto: Path
) -> ImageTexts:
    r, _ = await generate_structured(
        llm,
        role=ROLE,
        prompt=i.figure_description,
        system_prompt=texto("ia_personaje"),
        output=_Personaje,
        images=[boceto_para_la_ia(boceto)],
    )
    return ImageTexts(personaje=_una_linea(r.personaje), input_hash=input_hash)


def pedido_de_escena(i: ThumbnailInput, luz: str, historia: str) -> str:
    return texto(
        "ia_escena_pedido",
        escena=i.scene_text.strip() or "-",
        accion=i.figure_action.strip() or "-",
        personaje=i.figure_description,
        lugar=i.place_description.strip() or "-",
        luz=luz,
        casilla=message("miniatura.casilla_si" if i.en_su_lugar else "miniatura.casilla_no"),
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
        accion=_una_linea(r.accion),
        lugar=_una_linea(r.lugar),
        ficha=_revisada(r.ficha),
        avisos=[Aviso(tipo=a.tipo, texto=_una_linea(a.texto)) for a in r.avisos if a.texto.strip()][
            :AVISOS_MAX
        ],
        input_hash=input_hash,
    )


def _revisada(f: _Ficha) -> Ficha:
    """Lo que la ficha no puede decir a la vez: sin nada que la tape, está suelta; la sombra en la
    tela necesita una abertura."""
    d = {k: _una_linea(v) if isinstance(v, str) else v for k, v in f.model_dump().items()}
    d["cabeza"] = [_una_linea(c) for c in f.cabeza if c.strip()][:2] or ["head"]
    d["mano"] = d["mano"] or "hand"
    d["manos"] = min(max(f.manos, 0), 2)
    if d["como"] == "detras" and not d["tapa"]:
        d["como"] = "suelta"
    d["sombra"] = f.sombra and d["como"] == "abertura"
    return Ficha(**d)


def pedido_de_foto(txt: ImageTexts, escena: Scene, luz: str, camino: str) -> str:
    """El pedido de la foto (Qwen): el mockup manda en la composición y esto dice qué es cada cosa.
    El texto le gana al mockup: por eso sale de la misma lectura que la ficha."""
    f = escena.ficha
    return _una_linea(
        texto(
            "foto_muneco" if camino == "muneco" else "foto_mockup",
            personaje=txt.personaje,
            accion=escena.accion,
            lugar=escena.lugar,
            luz=luz,
            sombra=texto("sombra") if f.sombra else "",
            niebla=texto("niebla") if f.niebla else "",
        )
    )
