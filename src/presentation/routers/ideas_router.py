"""API de «Ideas», el anotador de las autoras (Spec-980). Nada de acá llama a una IA.

- `GET /ideas`: las ideas, las preguntas de ayuda, los niveles y los topes.
- `POST /ideas`, `PATCH /ideas/{id}`, `DELETE /ideas/{id}`: anotar, darle forma, borrar.
- `PUT /ideas/{id}/lugar`: el nivel y la posición.
- `GET /ideas/{id}/pistas`: a qué se parece y qué trae ya muy usado.
- `POST /ideas/{id}/historia`: crea la historia con la sinopsis y la enlaza.
- `PUT /ideas/{id}/historia`: la enlaza a una historia que ya existe, o a ninguna.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from src.application.services.authoring import catalog
from src.application.services.beat_spec_repository import BeatSpecRepository
from src.application.services.ideas.config import ideas_config
from src.application.services.ideas.pistas import Texto, comienzo, muy_usado, parecidas
from src.application.services.structure import DEFAULT_STRUCTURE
from src.config import settings
from src.domain.idea import Idea, Nivel
from src.infrastructure.database.repositories import SQLIdeaRepository, SQLStoryRepository
from src.messages import message
from src.presentation.routers.authoring_router import create_authoring_story
from src.presentation.schemas.authoring import DirectionForm

router = APIRouter(prefix="/ideas", tags=["ideas"])

_TOPES = {**ideas_config().topes.model_dump(), "sinopsis": catalog.topes()["premise"]}
# D8: crear la historia y enlazarla es una sola cosa. El Core es un solo proceso: alcanza
# con un turno para que un doble clic no cree dos.
_TURNO = asyncio.Lock()


class IdeaNueva(BaseModel):
    texto: str = Field(max_length=_TOPES["texto"])


class IdeaCambio(BaseModel):
    texto: str | None = Field(None, max_length=_TOPES["texto"])
    respuestas: dict[str, str] | None = None
    sinopsis: str | None = Field(None, max_length=_TOPES["sinopsis"])


class Lugar(BaseModel):
    nivel: Nivel
    posicion: int = Field(0, ge=0)


class HistoriaDeIdea(BaseModel):
    story_id: str | None = None


def _rechazar(clave: str, status: int = 422, **datos: object) -> HTTPException:
    return HTTPException(status_code=status, detail=message(f"ideas.{clave}", **datos))


async def _idea_or_404(idea_id: str) -> Idea:
    idea = await SQLIdeaRepository().una(idea_id)
    if idea is None:
        raise _rechazar("no_encontrada", 404)
    return idea


def _texto_or_422(texto: str) -> str:
    limpio = texto.strip()
    if not limpio:
        raise _rechazar("vacia")
    return limpio


def _vista(idea: Idea) -> dict:
    preguntas = [p.id for p in ideas_config().preguntas]
    return {
        **idea.model_dump(mode="json"),
        "respondidas": sum(bool(idea.respuestas.get(p)) for p in preguntas),
    }


@router.get("")
async def listar() -> dict:
    cfg = ideas_config()
    return {
        "ideas": [_vista(i) for i in await SQLIdeaRepository().todas()],
        "preguntas": [p.model_dump() for p in cfg.preguntas],
        "niveles": [n.model_dump() for n in cfg.niveles],
        "topes": _TOPES,
    }


@router.post("", status_code=201)
async def anotar(body: IdeaNueva) -> dict:
    return _vista(await SQLIdeaRepository().agregar(_texto_or_422(body.texto)))


@router.patch("/{idea_id}")
async def cambiar(idea_id: str, body: IdeaCambio) -> dict:
    await _idea_or_404(idea_id)
    respuestas = body.respuestas or {}
    conocidas = {p.id for p in ideas_config().preguntas}
    if set(respuestas) - conocidas:
        raise _rechazar("pregunta_desconocida")
    tope = _TOPES["respuesta"]
    if any(len(r) > tope for r in respuestas.values()):
        raise _rechazar("respuesta_larga", maximo=tope)
    await SQLIdeaRepository().cambiar(
        idea_id,
        texto=None if body.texto is None else _texto_or_422(body.texto),
        respuestas={k: v.strip() for k, v in respuestas.items()},
        sinopsis=None if body.sinopsis is None else body.sinopsis.strip(),
    )
    return _vista(await _idea_or_404(idea_id))


@router.put("/{idea_id}/lugar")
async def mover(idea_id: str, body: Lugar) -> dict:
    await _idea_or_404(idea_id)
    await SQLIdeaRepository().mover(idea_id, body.nivel, body.posicion)
    return _vista(await _idea_or_404(idea_id))


@router.delete("/{idea_id}", status_code=204)
async def borrar(idea_id: str) -> None:
    if not await SQLIdeaRepository().borrar(idea_id):
        raise _rechazar("no_encontrada", 404)


@router.get("/{idea_id}/pistas")
async def pistas(idea_id: str) -> dict:
    idea = await _idea_or_404(idea_id)
    texto = " ".join([idea.texto, *idea.respuestas.values()])
    otros = [
        Texto(
            "historia",
            str(s.id),
            s.title,
            (s.direction.premise if s.direction else "") or s.sinopsis or "",
        )
        for s in await SQLStoryRepository().list_all()
        if str(s.id) != idea.story_id
    ]
    # Una idea que ya es relato se compara por su historia: si no, saldría dos veces.
    otros += [
        Texto("idea", i.id, comienzo(i.texto), " ".join([i.texto, *i.respuestas.values()]))
        for i in await SQLIdeaRepository().todas()
        if i.id != idea_id and i.story_id is None
    ]
    return {
        "parecidas": [p.__dict__ for p in parecidas(texto, otros)],
        "muy_usado": muy_usado(f"{texto} {idea.sinopsis}"),
    }


def _largo_disponible() -> str:
    """El largo de siempre o, si está apagado, el primero que se pueda escribir (Spec-740)."""
    ids = BeatSpecRepository().structure_ids
    return next(
        (s for s in [DEFAULT_STRUCTURE, *ids] if settings.structure_enabled(s)), DEFAULT_STRUCTURE
    )


@router.post("/{idea_id}/historia", status_code=201)
async def empezar_el_relato(idea_id: str) -> dict:
    async with _TURNO:
        idea = await _idea_or_404(idea_id)
        if idea.story_id:
            raise _rechazar("ya_es_relato", 409)
        if not idea.sinopsis:
            raise _rechazar("falta_sinopsis")
        creada = await create_authoring_story(
            DirectionForm(
                title=comienzo(idea.texto),
                premise=idea.sinopsis,
                structure=_largo_disponible(),
            )
        )
        await SQLIdeaRepository().enlazar(idea_id, creada["story_id"])
    return {"story_id": creada["story_id"]}


@router.put("/{idea_id}/historia")
async def enlazar(idea_id: str, body: HistoriaDeIdea) -> dict:
    async with _TURNO:
        await _idea_or_404(idea_id)
        if body.story_id and await SQLStoryRepository().get_by_id(body.story_id) is None:
            raise _rechazar("historia_no_encontrada", 404)
        await SQLIdeaRepository().enlazar(idea_id, body.story_id or None)
    return _vista(await _idea_or_404(idea_id))
