"""Jobs de las miniaturas (Spec-790 §10.7): «Armar las miniaturas», «Que la IA la lea» (la
escena y el mockup, Spec-970) y «Hacer la más clara» (Spec-960).

Corre en el JobManager como el paquete para el video: sobrevive a cerrar la pestaña, un solo
job activo por historia, etapas por el bus y tiempo estimado. Relee la miniatura al arrancar
(lo guardado manda) y la guarda con la tanda nueva antes de publicar `done`.
"""

import asyncio
from uuid import UUID

import httpx

from src.application.services.authoring import context
from src.application.services.job_manager import JobRunner
from src.application.services.miniatura import titulo
from src.application.services.miniatura.arnes import Arnes, Etapa, carpeta_de
from src.application.services.streaming_service import stage_event
from src.config import settings
from src.domain.jobs import Job, JobKind
from src.domain.models import Story
from src.domain.streaming import StreamEvent, StreamEventType
from src.domain.thumbnail import Batch
from src.infrastructure.adapters.comfy.client import ComfyClient, ComfyError, ComfyPort
from src.infrastructure.adapters.ollama_adapter import descargar_modelo
from src.infrastructure.database.repositories import SQLThumbnailRepository
from src.infrastructure.factories import LLMFactory
from src.messages import message
from src.presentation.runtime import job_manager


def comfy_client() -> ComfyPort:
    """Punto único para reemplazar ComfyUI en los tests."""
    return ComfyClient()


def liberar_llm():
    """Spec-840: si el rol `miniatura` corre en Ollama, su modelo deja la GPU antes de ComfyUI."""
    if settings.role_provider("miniatura") != "ollama":
        return None
    modelo = settings.role_config("miniatura").get("model", "")
    return lambda: descargar_modelo(modelo)


def _arnes(story_id: UUID) -> Arnes:
    return Arnes(
        comfy_client(),
        carpeta_de(str(story_id)),
        llm=LLMFactory.get_provider(),
        liberar_llm=liberar_llm(),
    )


def _done(story_id: UUID) -> StreamEvent:
    return StreamEvent(event=StreamEventType.DONE, data={"story_id": str(story_id)})


def scene_runner(story: Story, de_nuevo: bool = True) -> JobRunner:
    """Spec-960 D9 y Spec-970 D7: la IA lee la escena y se arma el mockup. Con `de_nuevo`, sin lo
    que ella había corregido. Si la compu de las imágenes está apagada, queda solo la lectura."""

    def _run():
        async def _gen():
            repo = SQLThumbnailRepository()
            thumb = await repo.get(story.id)
            if thumb is None:
                raise ValueError(message("miniatura.no_existe"))
            if de_nuevo:
                thumb.input.scene_text = ""
                thumb.scene = None
            arnes = _arnes(story.id)
            try:
                async for paso in arnes.preparar(thumb, context.idea(story)):
                    yield stage_event(paso.stage, paso.beat, paso.total)
                await arnes.comfy.liberar()
            except (ComfyError, httpx.HTTPError, OSError):
                if thumb.scene is None:
                    raise
                thumb.mockup = None  # el de antes ya no es de esta escena
            await repo.save(thumb)
            yield _done(story.id)

        return _gen()

    return _run


def light_runner(story_id: UUID, opcion: str) -> JobRunner:
    """Spec-960 D11: la versión más clara de una opción. Solo archivos: no guarda la miniatura."""

    def _run():
        async def _gen():
            thumb = await SQLThumbnailRepository().get(story_id)
            if thumb is None:
                raise ValueError(message("miniatura.no_existe"))
            async for paso in _arnes(story_id).aclarar(thumb, opcion):
                yield stage_event(paso.stage, None, None)
            yield _done(story_id)

        return _gen()

    return _run


def thumbnail_runner(story: Story) -> JobRunner:
    story_id = story.id

    def _run():
        async def _gen():
            repo = SQLThumbnailRepository()
            thumb = await repo.get(story_id)
            if thumb is None:
                raise ValueError(message("miniatura.no_existe"))
            async for paso in _arnes(story_id).armar(thumb, context.idea(story)):
                if isinstance(paso, Etapa):
                    yield stage_event(paso.stage, paso.beat, paso.total)
                elif isinstance(paso, Batch):
                    thumb.batches.append(paso)
            if thumb.input.title_text.strip():  # Spec-850: el texto cargado se pone solo
                await asyncio.to_thread(titulo.poner, thumb, carpeta_de(str(story_id)))
            await repo.save(thumb)
            yield _done(story_id)

        return _gen()

    return _run


async def submit_thumbnail(story: Story) -> Job:
    """Lanza «Armar las miniaturas». Raises JobAlreadyActiveError."""
    return await job_manager.submit(story, JobKind.THUMBNAIL_BUILD, thumbnail_runner(story))


async def submit_scene(story: Story, de_nuevo: bool = True) -> Job:
    """Lanza «Que la IA la lea» o, sin `de_nuevo`, «Ver cómo queda» con lo que ella corrigió.
    Raises JobAlreadyActiveError."""
    return await job_manager.submit(story, JobKind.THUMBNAIL_SCENE, scene_runner(story, de_nuevo))


async def submit_light(story: Story, opcion: str) -> Job:
    """Lanza «Hacer la más clara». Raises JobAlreadyActiveError."""
    return await job_manager.submit(
        story, JobKind.THUMBNAIL_LIGHT, light_runner(story.id, opcion), params={"opcion": opcion}
    )
