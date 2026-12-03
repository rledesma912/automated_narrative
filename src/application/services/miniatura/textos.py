"""T3.3 (D27, D28): la IA separa lo que escribió Yael en el personaje solo, el lugar vacío y la
relación entre los dos, en inglés y en positivo. Los modelos de imagen dibujan todo lo que se
nombra y no entienden el «no» (cfg 1), así que nada crudo llega a ellos (E11c).

T6.5 (E11e): además mira los dos bocetos (primero el personaje, después el lugar) y nombra cada
cosa dibujada como lo que es de verdad: Qwen copia las formas tal cual y una planta ambigua
salía «fotografiada» como una persona.
"""

import io
import re
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps
from pydantic import BaseModel, create_model

from src.application.services.authoring.structured_llm import generate_structured
from src.application.services.miniatura.arte import Arte, texto
from src.domain.exceptions import LLMStructuredOutputError
from src.domain.interfaces import ImagenEntrada, LLMProvider
from src.domain.thumbnail import ImageTexts, ThumbnailInput

ROLE = "miniatura"
# Lado mayor de un boceto para la IA: alcanza para ver el trazo y queda lejos de los topes de
# las API (Claude reduce a ~1 568 px y no acepta más de 5 MB por imagen).
LADO_MAX = 1536


class _Salida(BaseModel):
    personaje: str
    escenario: str
    relacion: str
    accion: str  # Spec-840: lo que hace, en inglés y en positivo
    a_medio_ver: Literal["no", "poco", "mucho"]
    interior: bool = False  # Spec-860


class _Cosa(BaseModel):
    cosa: str
    caja: list[int]  # x0, y0, x1, y1, de 0 a 1000


class _Cosas(BaseModel):
    cosas: list[_Cosa]


def posicion(caja: list[int], arte: Arte) -> str:
    """D18: de la caja, la posición en palabras (izquierda, centro o derecha; adelante si llega
    abajo)."""
    u = arte.ubicacion
    x0, _, x1, y1 = caja
    x = (x0 + x1) / 2
    lado = "izquierda" if x < u.izquierda else "derecha" if x > u.derecha else "centro"
    return u.nombres[f"{lado}_adelante" if y1 >= u.adelante else lado]


def ventana_de(cosas: list[_Cosa], arte: Arte) -> list[int]:
    """Spec-860 D6: la caja de la ventana más grande (vacía si no hay)."""

    def area(c: list[int]) -> int:
        return max(0, c[2] - c[0]) * max(0, c[3] - c[1])

    cajas = [
        [min(1000, max(0, v)) for v in c.caja]
        for c in cosas
        if arte.ventana.palabra in c.cosa.lower()
        and not any(x in c.cosa.lower() for x in arte.ventana.excluye)
    ]
    mejor = max(cajas, key=area, default=[])
    return mejor if mejor and area(mejor) else []


async def ubicar(
    llm: LLMProvider, i: ThumbnailInput, boceto: Path, arte: Arte
) -> tuple[str, list[int]]:
    """D18: la IA local señala cada cosa en el boceto y Python dice dónde está: sola ponía a la
    izquierda lo que estaba a la derecha. Vacío si no se pudo. Con la lista va la caja de la
    ventana (Spec-860)."""
    try:
        r, _ = await generate_structured(
            llm,
            role=ROLE,
            prompt=texto("ia_ubicar", lugar=i.place_description),
            system_prompt="",
            output=_Cosas,
            images=[boceto_para_la_ia(boceto)],
        )
    except LLMStructuredOutputError:
        return "", []
    cosas = [c for c in r.cosas if len(c.caja) == 4 and c.cosa.strip()]
    lista = "\n".join(f"- {c.cosa.strip()}: {posicion(c.caja, arte)}" for c in cosas)
    return lista, ventana_de(cosas, arte)


def _medido(lista: str) -> str:
    return texto("ia_medido", lista=lista) if lista else ""


def escenario_medido(medido: str, escenario: str) -> str:
    """D18: el lugar, con la lista medida tal cual; de la IA queda solo la última frase (lo que se
    ve a lo lejos). Al redactar volvía a correr las cosas de lado."""
    if not medido:
        return escenario
    cosas = "; ".join(x.removeprefix("- ").replace(": ", " ") for x in medido.splitlines())
    lejos = re.split(r"(?<=\.)\s+", escenario.strip())[-1]
    return f"{cosas[:1].upper()}{cosas[1:]}. {lejos}"


def _accion(i: ThumbnailInput) -> str:
    return i.figure_action.strip() or "-"


def retoques(i: ThumbnailInput, arte: Arte) -> tuple[bool, bool]:
    """Spec-840 D14 y D15: (los ojos son rojos, se limpian las manchas naranjas). Se limpia solo si
    nada de lo que escribió Yael puede ser cálido a propósito y los ojos no son de otro color."""
    r = arte.retoque

    def trae(frase: str, raices: list[str]) -> bool:
        return any(re.search(rf"\b{re.escape(x)}", frase) for x in raices)

    texto_ = f"{i.figure_description}. {i.figure_action}".lower()
    frases = re.split(r"[.,;:\n]|\by\b|\bcon\b|\band\b|\bwith\b", texto_)
    de_ojos = [f for f in frases if trae(f, r.ojos)]
    otras = [f for f in frases if f not in de_ojos]
    rojos = any(trae(f, r.rojo) for f in de_ojos)
    a_proposito = trae(texto_, r.calido) or any(trae(f, r.rojo) for f in otras)
    return rojos, not a_proposito and (rojos or not de_ojos)


def pedido(i: ThumbnailInput) -> str:
    return texto(
        "ia_pedido", personaje=i.figure_description, accion=_accion(i), lugar=i.place_description
    )


def boceto_para_la_ia(ruta: Path) -> ImagenEntrada:
    """El boceto en JPG, con el lado mayor en `LADO_MAX` como mucho."""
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
    llm: LLMProvider,
    i: ThumbnailInput,
    input_hash: str,
    bocetos: list[Path] | None = None,
    medido: str = "",
    ventana: list[int] | None = None,
) -> ImageTexts:
    r, _ = await generate_structured(
        llm,
        role=ROLE,
        prompt=pedido(i) + _medido(medido),
        system_prompt=texto("ia_sistema"),
        output=_Salida,
        images=[boceto_para_la_ia(b) for b in bocetos or []],
    )
    return ImageTexts(
        personaje=" ".join(r.personaje.split()),
        escenario=escenario_medido(medido, " ".join(r.escenario.split())),
        relacion=" ".join(r.relacion.split()),
        accion=" ".join(r.accion.split()),
        a_medio_ver=r.a_medio_ver,
        medido=medido,
        interior=r.interior,
        ventana=ventana or [],
        input_hash=input_hash,
    )


# ── Spec-820 S2: los prompts de la foto única ─────────────────────────────────────
class _Foto(BaseModel):
    prompt: str
    luz: str  # qué luz y qué cobertura eligió, en castellano (para el registro)


def _salida_fotos(claves: list[str], reimaginar: list[str] = ()) -> type[BaseModel]:
    campos: dict = {k: (_Foto, ...) for k in claves}
    campos |= {f"reimaginar_{v}": (str, ...) for v in reimaginar}
    return create_model("_Fotos", **campos)


def sistema_de_fotos(en_su_lugar: bool) -> str:
    """La guía de la IA de las fotos: lo común y las tomas (las 4 plantillas o, con la casilla,
    las de su composición y los pedidos de «Parecida», Spec-840)."""
    tomas = "ia_foto_tomas_en_su_lugar" if en_su_lugar else "ia_foto_tomas_plantillas"
    return texto("ia_foto_sistema", tomas=texto(tomas))


def reimaginar_fijo(t: ImageTexts, variacion: str) -> str:
    """El pedido a Qwen para «Parecida» sin IA (o si la IA nombra lo que se dibuja)."""
    return texto(
        "reimaginar",
        accion=t.accion or texto("reimaginar_sin_accion"),
        variacion=variacion,
        personaje=t.personaje,
        escenario=t.escenario,
    )


def foto_fija(t: ImageTexts, detras: bool) -> str:
    """El prompt de siempre (sin IA o si la IA nombra lo que se dibuja)."""
    base = texto("una_foto", personaje=t.personaje, escenario=t.escenario)
    return f"{base} {texto('detras')}" if detras else base


def de_noche(prompt_: str, interior: bool, halloween: bool) -> str:
    """Spec-860: lo que el código suma a cada prompt de foto o de escena. No depende de la IA."""
    partes = [texto("noche"), prompt_, texto("noche_interior" if interior else "noche_exterior")]
    if halloween:
        partes.append(texto("noche_halloween"))
    return " ".join(partes)


def se_dibujan(prompt_: str, lugar: str, arte: Arte) -> list[str]:
    """D8: las palabras del prompt que el modelo dibujaría y que el lugar de Yael no trae."""
    p, lugar_ = prompt_.lower(), lugar.lower()
    return [
        palabra
        for palabra, permitidas in arte.se_dibujan.items()
        if palabra in p and not any(x in lugar_ for x in permitidas)
    ]


def referencias(carpeta: Path) -> list[Path]:
    return sorted(carpeta.glob("*.jpg"))


async def prompts_de_foto(
    llm: LLMProvider,
    i: ThumbnailInput,
    t: ImageTexts,
    bocetos: list[Path],
    refs: list[Path],
    arte: Arte,
    claves: list[str] | None = None,
    reimaginar: dict[str, str] | None = None,
    medir: bool = False,
) -> dict[str, str]:
    """S2: la IA de la nube escribe el prompt de cada plantilla mirando los bocetos y las
    miniaturas de referencia (solo la luz). Las imágenes las hace Z-Image (D1). Si un prompt
    nombra algo que se dibuja (D8), se pide de nuevo una vez; si insiste, va el fijo.

    Spec-840: con la casilla, `claves` son las tomas fieles y `reimaginar` ({variación: pedido
    sin IA}) suma los pedidos de «Parecida» (`reimaginar_<variación>` en la salida). Para la
    foto de una «Parecida», `bocetos` = el del personaje y la escena que armó Qwen."""
    en_su_lugar = claves is not None
    claves = claves if claves is not None else list(arte.plantillas)
    reimaginar = reimaginar or {}
    pedido_ = texto(
        "ia_foto_pedido",
        personaje=i.figure_description,
        accion=_accion(i),
        lugar=i.place_description,
        relacion=t.relacion or "-",
        escenario=t.escenario,  # Spec-840: cosa por cosa, para que la foto no las borre
        plantillas=", ".join(claves),
    )
    if medir:
        pedido_ += _medido(t.medido)
    imagenes = [boceto_para_la_ia(p) for p in [*bocetos, *refs]]
    salida = _salida_fotos(claves, list(reimaginar))
    claves = [*claves, *(f"reimaginar_{v}" for v in reimaginar)]
    fotos: dict[str, str] = {}
    malas: list[str] = []
    for intento in range(2):
        aviso = texto("ia_foto_reintento", palabras=", ".join(malas)) if malas else ""
        r, _ = await generate_structured(
            llm,
            role=ROLE,
            prompt=pedido_ + aviso,
            system_prompt=sistema_de_fotos(en_su_lugar),
            output=salida,
            images=imagenes,
        )
        malas = []
        for k in claves:
            if k in fotos:
                continue
            valor = getattr(r, k)
            p = " ".join((valor if isinstance(valor, str) else valor.prompt).split())
            dibujan = se_dibujan(p, i.place_description, arte)
            if dibujan and intento == 0:
                malas += dibujan
            elif not dibujan:
                fotos[k] = p
        if not malas:
            break
    escondida = t.a_medio_ver == "mucho"
    for v, variacion in reimaginar.items():
        fotos.setdefault(f"reimaginar_{v}", reimaginar_fijo(t, variacion))
    for k in claves:
        fotos.setdefault(k, foto_fija(t, escondida and k in arte.fundido.detras_en))
    return fotos
