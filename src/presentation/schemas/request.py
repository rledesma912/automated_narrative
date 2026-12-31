"""Request schemas."""

from typing import Optional
from uuid import UUID

from pydantic import AliasChoices, BaseModel, Field

from src.domain.jobs import JobKind


class StoryCreateRequest(BaseModel):
    """Request for creating a story."""

    title: str
    protagonista: str
    relator: str
    escenarios: str
    sinopsis: str
    genero: str = ""
    subgenero: str = ""
    reglas: list[str] = Field(default_factory=list)
    # El wizard web lo envía como `storyteller_config` (mismo nombre que el YAML).
    narrator_config: Optional[dict] = Field(
        default=None,
        validation_alias=AliasChoices("narrator_config", "storyteller_config"),
    )
    personajes_full: list[dict] = Field(default_factory=list)


class JobCreateRequest(BaseModel):
    """Request para lanzar un job (Spec-460).

    `regenerate_voz` requiere `beat` y `narrative_id` (Spec-430); `video_script`,
    `narrative_id` (Spec-610).
    """

    kind: JobKind = JobKind.FULL_GENERATION
    beat: int | None = None
    narrative_id: UUID | None = None
    # Spec-830: `calabaza_video` → qué video (intro | outro), qué paso (voz | tomas | toma |
    # armar) y, para «Otra toma», de qué tramo.
    cual: str | None = None
    paso: str | None = None
    tramo: int | None = None
    # Spec-960: `thumbnail_light` → de qué opción de la última tanda.
    opcion: str | None = None
    # Spec-970: `thumbnail_scene` con lo que ella corrigió («Ver cómo queda»).
    conservar: bool = False


class ActTextUpdateRequest(BaseModel):
    """Spec-610 T1.2: el texto corregido de un acto del relato.

    `base` (Spec-930) es lo que había en ese acto según la página: si no es lo guardado, no se
    pisa. Falta solo en una pestaña abierta con el código de antes."""

    text: str
    base: str | None = None
