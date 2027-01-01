"""Job router — comandos de generación y SSE de detalle por job (Spec-460 S3)."""

from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

from src.application.services.calabaza.config import CUALES, biblioteca
from src.application.services.calabaza.servicio import PASOS
from src.application.services.event_bus import job_channel
from src.application.services.job_manager import JobAlreadyActiveError, StructureDisabledError
from src.application.services.miniatura.arnes import carpeta_de, validar
from src.application.services.narrative_acts import same_structure
from src.config import settings
from src.domain.jobs import Job, JobKind, JobStatus
from src.domain.models import StructureId
from src.domain.streaming import StreamEvent, StreamEventType
from src.infrastructure.database.repositories import (
    SQLBeatRepository,
    SQLGeneratedNarrativeRepository,
    SQLJobRepository,
    SQLStoryRepository,
    SQLThumbnailRepository,
    SQLVideoScriptRepository,
)
from src.messages import message
from src.presentation.authoring_jobs import AUTHORING_KINDS, submit_authoring
from src.presentation.calabaza_jobs import submit_calabaza
from src.presentation.generation import submit_full_generation, submit_regenerate_voz
from src.presentation.runtime import event_bus, job_manager
from src.presentation.schemas.request import JobCreateRequest
from src.presentation.schemas.response import JobResponse
from src.presentation.thumbnail_jobs import submit_light, submit_scene, submit_thumbnail
from src.presentation.video_jobs import submit_video_script

router = APIRouter(tags=["Jobs"])

_TERMINAL_EVENTS = (StreamEventType.DONE, StreamEventType.ERROR)


def _to_response(job: Job) -> JobResponse:
    return JobResponse(
        job_id=str(job.id),
        story_id=str(job.story_id),
        kind=job.kind.value,
        status=job.status.value,
        stage=job.stage.value if job.stage else None,
        beat=job.beat,
        total_beats=job.total_beats,
        error=job.error,
        narrative_id=str(job.narrative_id) if job.narrative_id else None,
        params=job.params,
        started_at=job.started_at.isoformat() if job.started_at else None,
        finished_at=job.finished_at.isoformat() if job.finished_at else None,
        elapsed_seconds=job.elapsed_seconds(),
    )


def _structure_disabled(exc: StructureDisabledError) -> JSONResponse:
    """Spec-740 D3: no hay un job en curso, así que sin `job_id` ni `X-Job-Id`."""
    return JSONResponse(status_code=409, content={"detail": str(exc)})


def _already_active(job_id: UUID | None) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "detail": message("api.generacion_en_curso"),
            "job_id": str(job_id) if job_id else None,
        },
    )


async def _get_job_or_404(job_id: str) -> Job:
    try:
        job = await SQLJobRepository().get(UUID(job_id))
    except ValueError:
        job = None
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job no encontrado: {job_id}")
    return job


@router.post("/stories/{story_id}/jobs", status_code=202, response_model=JobResponse)
async def create_job(story_id: str, request: JobCreateRequest):
    """Lanza un job sobre la historia y responde al instante (202).

    - `full_generation`: pipeline completo.
    - `regenerate_voz`: re-narra la Voz del acto `beat` del relato `narrative_id`.
    """
    story = await SQLStoryRepository().get_by_id(UUID(story_id))
    if story is None:
        raise HTTPException(status_code=404, detail=f"Historia no encontrada: {story_id}")
    # Primero el job activo: si una generación en curso ya limpió los actos, validar
    # antes respondía 422 («el acto no está narrado») en vez de 409 con el job.
    active = await SQLJobRepository().get_active_for_story(story.id)
    if active is not None:
        return _already_active(active.id)
    if request.kind in (JobKind.THUMBNAIL_BUILD, JobKind.THUMBNAIL_SCENE, JobKind.THUMBNAIL_LIGHT):
        # Spec-790: las miniaturas no dependen del largo ni de la IA de texto.
        await _validate_thumbnail(story)
        try:
            if request.kind == JobKind.THUMBNAIL_SCENE:
                return _to_response(await submit_scene(story, de_nuevo=not request.conservar))
            if request.kind == JobKind.THUMBNAIL_LIGHT:
                await _validate_light(story, request.opcion)
                return _to_response(await submit_light(story, request.opcion))
            return _to_response(await submit_thumbnail(story))
        except JobAlreadyActiveError as exc:
            return _already_active(exc.job_id)
    if request.kind == JobKind.CALABAZA_VIDEO:
        # Spec-830: el video de la Calabaza no usa la IA de texto.
        await _validate_calabaza(story, request)
        try:
            return _to_response(
                await submit_calabaza(
                    story, request.narrative_id, request.cual, request.paso, request.tramo
                )
            )
        except JobAlreadyActiveError as exc:
            return _already_active(exc.job_id)
        except StructureDisabledError as exc:
            return _structure_disabled(exc)
    if not settings.structure_enabled(story.structure):
        # Spec-740 D3: antes que las validaciones, el motivo de fondo (el largo no se escribe).
        return _structure_disabled(StructureDisabledError(story.structure))
    try:
        if request.kind == JobKind.VIDEO_SCRIPT:
            await _validate_video_script(story, request)
            job = await submit_video_script(story, request.narrative_id)
        elif request.kind == JobKind.REGENERATE_VOZ:
            await _validate_regenerate_voz(story, request)
            job = await submit_regenerate_voz(story, request.beat, request.narrative_id)
        elif request.kind in AUTHORING_KINDS:
            _validate_authoring(story, request.kind)
            job = await submit_authoring(story, request.kind)
        else:
            job = await submit_full_generation(story)
    except JobAlreadyActiveError as exc:
        return _already_active(exc.job_id)
    except StructureDisabledError as exc:
        return _structure_disabled(exc)
    return _to_response(job)


async def _validate_thumbnail(story) -> None:
    """Spec-790: faltan los bocetos o cómo es el personaje → 422 al instante."""
    thumb = await SQLThumbnailRepository().get(story.id)
    if thumb is None:
        raise HTTPException(status_code=422, detail=message("miniatura.falta_boceto_personaje"))
    try:
        validar(thumb, carpeta_de(str(story.id)))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


async def _validate_light(story, opcion: str | None) -> None:
    """Spec-960 D11: una opción de la última tanda que conserve su foto sin color."""
    batch = (await SQLThumbnailRepository().get(story.id)).last_batch
    foto = (
        carpeta_de(str(story.id)) / f"tanda_{batch.n if batch else 0}" / f"{opcion}_sin_color.png"
    )
    if not batch or opcion not in {i.template for i in batch.images} or not foto.exists():
        raise HTTPException(status_code=422, detail=message("miniatura.falta_la_foto"))


async def _validate_calabaza(story, request: JobCreateRequest) -> None:
    """Spec-830: el video sale del paquete de una versión de esta historia."""
    await _validate_video_script(story, request)
    if await SQLVideoScriptRepository().get_by_narrative(request.narrative_id) is None:
        raise HTTPException(status_code=422, detail=message("calabaza.sin_paquete"))
    if request.cual not in CUALES:
        raise HTTPException(status_code=422, detail=message("calabaza.cual_invalido"))
    if request.paso not in PASOS:
        raise HTTPException(
            status_code=422, detail=message("calabaza.paso_invalido", paso=request.paso)
        )
    if request.paso == "toma" and request.tramo is None:
        raise HTTPException(status_code=422, detail=message("calabaza.falta_tramo"))
    try:
        biblioteca()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


def _validate_authoring(story, kind: JobKind) -> None:
    """Spec-530: el taller y la escaleta parten de la dirección; revisar, de una escaleta."""
    if kind == JobKind.VERIFY_OUTLINE:
        if not story.outline:
            raise HTTPException(status_code=422, detail=message("api.sin_escaleta_para_revisar"))
        return
    if story.direction is None or not story.direction.premise.strip():
        raise HTTPException(status_code=422, detail=message("api.falta_de_que_trata"))


async def _validate_video_script(story, request: JobCreateRequest) -> None:
    """Spec-610: el paquete se arma sobre una variante de esta historia."""
    if request.narrative_id is None:
        raise HTTPException(status_code=422, detail=message("video.falta_el_relato"))
    narrative = await SQLGeneratedNarrativeRepository().get_by_id(request.narrative_id)
    if narrative is None or narrative.story_template_id != story.id:
        raise HTTPException(status_code=404, detail=message("video.relato_de_otra_historia"))


async def _validate_regenerate_voz(story, request: JobCreateRequest) -> None:
    """Chequeos previos para responder al instante en vez de fallar dentro del job."""
    if request.beat is None or request.narrative_id is None:
        raise HTTPException(status_code=422, detail="regenerate_voz requiere beat y narrative_id")
    narrative = await SQLGeneratedNarrativeRepository().get_by_id(request.narrative_id)
    mine = narrative is not None and narrative.story_template_id == story.id
    # Spec-650 D11: una versión escrita con el otro largo no se regenera por actos (la
    # escaleta de ahora no se corresponde con su prosa). Va antes que «acto sin narrar»:
    # cambiar el largo borra la prosa de la última generación y ese aviso no diría por qué.
    if mine and not same_structure(story, narrative):
        # 422, no 409: en el front un 409 es «la IA ya está trabajando» (Spec-460).
        raise HTTPException(status_code=422, detail=message("api.version_de_otro_largo"))
    beat = next((b for b in story.beats if b.number == request.beat), None)
    if beat is None or not beat.has_content():
        raise HTTPException(
            status_code=422, detail=message("api.acto_sin_narrar", acto=request.beat)
        )
    if not mine:
        raise HTTPException(status_code=404, detail="Relato no encontrado para esta historia")


@router.get("/stories/{story_id}/jobs/active", response_model=JobResponse)
async def get_active_job(story_id: str):
    """Job en curso de la historia (404 si no hay)."""
    try:
        job = await SQLJobRepository().get_active_for_story(UUID(story_id))
    except ValueError:
        job = None
    if job is None:
        raise HTTPException(status_code=404, detail="La historia no tiene un job en curso")
    return _to_response(job)


# Declarada antes de /jobs/{job_id}: si no, "estimates" se toma como un id.
@router.get("/jobs/estimates")
async def get_estimates(
    structure: StructureId = "medio", story_id: str | None = None
) -> dict[str, dict]:
    """Duración estimada de cada tipo de job con el perfil activo (Spec-510), para una
    historia de ese largo (Spec-650: `?structure=corto`, o `?story_id=` y el largo sale
    de la historia; una historia que no existe usa `structure`)."""
    if story_id:
        try:
            story = await SQLStoryRepository().get_by_id(UUID(story_id))
        except ValueError:
            story = None
        if story is not None:
            structure = story.structure
    return await job_manager.estimates(structure)


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job(job_id: str):
    return _to_response(await _get_job_or_404(job_id))


@router.post("/jobs/{job_id}/cancel", response_model=JobResponse)
async def cancel_job(job_id: str):
    """Cancela un job en curso: detiene el pipeline y lo deja `failed`."""
    job = await _get_job_or_404(job_id)
    if not await job_manager.cancel(job.id):
        raise HTTPException(status_code=409, detail="El job no está en curso")
    return _to_response(await _get_job_or_404(job_id))


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str, last_event_id: str | None = Header(None)):
    """SSE de detalle del job: replay + eventos en vivo. Nunca arranca trabajo."""
    job = await _get_job_or_404(job_id)
    return EventSourceResponse(stream_job_events(job, parse_last_event_id(last_event_id)))


def parse_last_event_id(value: str | None) -> int | None:
    try:
        return int(value) if value else None
    except ValueError:
        return None


async def stream_job_events(job: Job, last_event_id: int | None = None) -> AsyncIterator[dict]:
    """Eventos SSE de un job, listos para `EventSourceResponse`.

    - Job activo o terminado hace poco (canal vivo): replay desde `last_event_id`
      y después en vivo, hasta `done`/`stream_error`.
    - Canal ya descartado (TTL): reproduce los beats desde la DB y cierra.
    """
    channel = job_channel(job.id)
    if not (job.is_active or event_bus.has_channel(channel)):
        async for event in _replay_from_db(job):
            yield event.to_sse()
        return

    queue, replay = event_bus.subscribe(channel, last_event_id)
    try:
        for event in replay:
            yield event.to_sse()
            if event.event in _TERMINAL_EVENTS:
                return
        while True:
            event = await queue.get()
            yield event.to_sse()
            if event.event in _TERMINAL_EVENTS:
                return
    finally:
        event_bus.unsubscribe(channel, queue)


async def _replay_from_db(job: Job) -> AsyncIterator[StreamEvent]:
    for beat in await SQLBeatRepository().get_by_story(job.story_id):
        if beat.generated_act:
            yield StreamEvent(
                event=StreamEventType.BEAT_DONE,
                data={"number": beat.number, "content": beat.generated_act},
            )
    if job.status == JobStatus.DONE:
        yield StreamEvent(
            event=StreamEventType.DONE,
            data={
                "story_id": str(job.story_id),
                "narrative_id": str(job.narrative_id) if job.narrative_id else None,
                "read_only": True,
            },
        )
    else:
        yield StreamEvent(event=StreamEventType.ERROR, data={"msg": job.error or "falló"})
