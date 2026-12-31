"""Job del video de la Calabaza (Spec-830): la voz, las tomas, una toma más o el armado.

Corre en el JobManager como las miniaturas: sobrevive a cerrar la pestaña, un solo job activo por
historia, etapas por el bus (`calabaza_voz`, `esperando_gpu`, `calabaza_tomas`, `calabaza_armando`)
y tiempo estimado por paso. Relee el texto del paquete al arrancar (lo guardado manda).
"""

from uuid import UUID

from src.application.services.calabaza.servicio import VideoCalabaza, estimar, leer_estado
from src.application.services.job_manager import JobRunner
from src.application.services.streaming_service import stage_event
from src.application.services.video.files import slug
from src.domain.jobs import Job, JobKind
from src.domain.models import Story
from src.domain.streaming import StreamEvent, StreamEventType
from src.infrastructure.adapters.audiogen.client import AudiogenClient, AudiogenPort
from src.infrastructure.adapters.comfy.client import ComfyClient
from src.infrastructure.adapters.muneco.client import MunecoClient, MunecoPort
from src.infrastructure.adapters.whisper.client import WhisperClient, WhisperPort
from src.infrastructure.database.repositories import (
    SQLGeneratedNarrativeRepository,
    SQLVideoScriptRepository,
)
from src.infrastructure.factories import LLMFactory
from src.messages import message
from src.presentation.runtime import job_manager


def comfy_client():
    """Punto único para reemplazar ComfyUI en los tests (LTX tarda: timeout largo)."""
    return ComfyClient(timeout=3600)


def audiogen_client() -> AudiogenPort:
    """Punto único para reemplazar audiogen en los tests."""
    return AudiogenClient()


def muneco_client() -> MunecoPort:
    """Punto único para reemplazar el muñeco en los tests."""
    return MunecoClient()


def whisper_client() -> WhisperPort:
    """Punto único para reemplazar Whisper en los tests."""
    return WhisperClient()


async def texto_y_titulo(narrative_id: UUID, cual: str) -> tuple[str, str]:
    narrative = await SQLGeneratedNarrativeRepository().get_by_id(narrative_id)
    script = await SQLVideoScriptRepository().get_by_narrative(narrative_id)
    if narrative is None or script is None:
        raise ValueError(message("calabaza.sin_paquete"))
    return getattr(script.calabaza, cual), narrative.title


def calabaza_runner(
    story_id: UUID, narrative_id: UUID, cual: str, paso: str, tramo: int | None
) -> JobRunner:
    def _run():
        async def _gen():
            texto, titulo = await texto_y_titulo(narrative_id, cual)
            servicio = VideoCalabaza(
                comfy_client(),
                audiogen_client(),
                muneco=muneco_client(),
                whisper=whisper_client(),
                llm=LLMFactory.get_provider(),
            )
            async for p in servicio.correr(
                str(narrative_id), cual, paso, texto, titulo, slug(titulo), tramo
            ):
                yield stage_event(p.stage, p.beat, p.total)
            yield StreamEvent(
                event=StreamEventType.DONE,
                data={"story_id": str(story_id), "cual": cual, "paso": paso},
            )

        return _gen()

    return _run


async def submit_calabaza(
    story: Story, narrative_id: UUID, cual: str, paso: str, tramo: int | None
) -> Job:
    """Lanza un paso del video de la Calabaza. Raises JobAlreadyActiveError."""
    texto, _ = await texto_y_titulo(narrative_id, cual)
    estado, _ = leer_estado(str(narrative_id), cual)
    return await job_manager.submit(
        story,
        JobKind.CALABAZA_VIDEO,
        calabaza_runner(story.id, narrative_id, cual, paso, tramo),
        params={
            "narrative_id": str(narrative_id),
            "cual": cual,
            "paso": paso,
            "tramo": tramo,
            "estimated_seconds": estimar(paso, texto, estado),
        },
    )
