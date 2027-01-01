"""Jobs de generación asíncrona (Spec-460).

Un job es una ejecución de trabajo LLM (generación completa o regeneración de
un acto) que corre en background, desacoplada de cualquier conexión HTTP.
"""

import uuid
from datetime import datetime
from enum import Enum

from pydantic import UUID4, BaseModel, Field

from src.utils.timezone import now_argentina


class JobKind(str, Enum):
    """Tipo de trabajo."""

    FULL_GENERATION = "full_generation"
    REGENERATE_VOZ = "regenerate_voz"
    # Spec-530: asistente de autoría.
    CONSULT = "consult"  # una ronda del taller
    PLAN_OUTLINE = "plan_outline"  # armar la escaleta (y revisarla)
    VERIFY_OUTLINE = "verify_outline"  # revisar la escaleta
    SUGGEST_FORM = "suggest_form"  # Spec-670: sugerir la clase de historia
    # Spec-610: el paquete para el video (guion, la calabaza y el mapa).
    VIDEO_SCRIPT = "video_script"
    # Spec-790: las 4 miniaturas para YouTube.
    THUMBNAIL_BUILD = "thumbnail_build"
    # Spec-960: que la IA lea la escena (solo texto) y la versión más clara de una foto.
    THUMBNAIL_SCENE = "thumbnail_scene"
    THUMBNAIL_LIGHT = "thumbnail_light"
    # Spec-830: el video de la Calabaza (la voz, las tomas, una toma más o el armado).
    CALABAZA_VIDEO = "calabaza_video"


class JobStatus(str, Enum):
    """Ciclo de vida: queued → running → done | failed."""

    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


ACTIVE_JOB_STATUSES = (JobStatus.QUEUED, JobStatus.RUNNING)

# Los motivos de fallo que no vienen del pipeline («cancelada por el usuario»…) son
# texto para la pantalla: viven en config/core_messages.yaml (`job.*`, Spec-620).


class JobStage(str, Enum):
    """Etapa del pipeline en la que está el job."""

    VOZ = "voz"
    JOURNAL = "journal"
    CONSOLIDANDO = "consolidando"
    # Spec-530: asistente de autoría.
    CONSULTOR = "consultor"
    PLANIFICADOR = "planificador"
    VERIFICADOR = "verificador"
    # Spec-610: el paquete para el video.
    GUIONISTA = "guionista"
    # Spec-790: las miniaturas.
    ESPERANDO_GPU = "esperando_gpu"
    PERSONAJE = "personaje"
    ESCENARIO = "escenario"
    COMPONIENDO = "componiendo"
    ESCENA = "escena"  # Spec-960
    ACLARANDO = "aclarando"
    # Spec-830: el video de la Calabaza.
    CALABAZA_VOZ = "calabaza_voz"
    CALABAZA_MOVIMIENTOS = "calabaza_movimientos"
    CALABAZA_GUIA = "calabaza_guia"
    CALABAZA_TOMAS = "calabaza_tomas"
    CALABAZA_ARMANDO = "calabaza_armando"


class Job(BaseModel):
    """Ejecución de un trabajo de generación sobre una historia."""

    id: UUID4 = Field(default_factory=uuid.uuid4)
    story_id: UUID4
    kind: JobKind
    status: JobStatus = JobStatus.QUEUED
    stage: JobStage | None = None
    beat: int | None = None
    total_beats: int | None = None
    params: dict = Field(default_factory=dict)
    error: str | None = None
    narrative_id: UUID4 | None = None
    created_at: datetime = Field(default_factory=now_argentina)
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @property
    def is_active(self) -> bool:
        return self.status in ACTIVE_JOB_STATUSES

    def elapsed_seconds(self, now: datetime | None = None) -> int | None:
        """Segundos desde que arrancó hasta que terminó (o hasta `now`) — Spec-510."""
        if self.started_at is None:
            return None
        end = self.finished_at or now or now_argentina()
        return max(0, int((end - self.started_at).total_seconds()))
