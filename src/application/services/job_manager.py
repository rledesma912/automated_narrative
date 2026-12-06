"""JobManager — ejecuta jobs de generación en background (Spec-460).

Reemplazó a StreamSessionManager (Spec-220). Cada job corre como una `asyncio.Task` propia,
independiente de cualquier conexión HTTP: cerrar la pestaña no lo detiene, y
cancelarlo (`cancel()`) sí lo detiene de verdad.

Por cada job:
- canal `job:<id>` del EventBus: todos los eventos del pipeline (detalle + prosa);
- canal `global`: ciclo de vida liviano (`job_started`, `job_progress`,
  `job_done`, `job_failed`) para la banda de generación y los botones;
- tabla `generation_job`: estado, etapa y resultado persistidos.

El pipeline se inyecta como `run`: una callable sin args que devuelve un
`AsyncIterator[StreamEvent]` (p.ej. `stream_story(...)`). Así la capa de
aplicación no conoce el cableado del LLM.
"""

import asyncio
import logging
import sqlite3
from collections.abc import AsyncIterator, Callable
from datetime import timedelta
from uuid import UUID

from src.application.services.beat_spec_repository import BeatSpecRepository
from src.application.services.event_bus import GLOBAL_CHANNEL, EventBus, job_channel
from src.application.services.job_duration_estimator import JobDurationEstimator
from src.application.services.structure import DEFAULT_STRUCTURE
from src.config import settings, use_profile
from src.domain import llm_context
from src.domain.jobs import (
    Job,
    JobKind,
    JobStage,
    JobStatus,
)
from src.domain.models import Story, StoryStatus
from src.domain.streaming import StreamEvent, StreamEventType
from src.messages import message
from src.utils.timezone import now_argentina

logger = logging.getLogger(__name__)

CHANNEL_TTL_SECONDS = 600  # el replay del job queda disponible 10 min tras terminar
RECENT_WINDOW = timedelta(seconds=60)  # terminados que entran en el snapshot

JobRunner = Callable[[], AsyncIterator[StreamEvent]]


def _parse_uuid(value) -> UUID | None:
    try:
        return UUID(str(value)) if value else None
    except ValueError:
        return None


class JobAlreadyActiveError(Exception):
    """La historia ya tiene un job `queued`/`running` (→ 409 en la API)."""

    def __init__(self, job_id: UUID | None) -> None:
        super().__init__(message("job.ya_activo", job=job_id))
        self.job_id = job_id


class StructureDisabledError(Exception):
    """Spec-740 D3: el largo de la historia está deshabilitado (`LLM_PROFILE_<LARGO>=off`)."""

    def __init__(self, structure: str) -> None:
        super().__init__(message(f"job.{structure}_deshabilitado"))
        self.structure = structure


class JobManager:
    def __init__(
        self,
        bus: EventBus,
        job_repo,
        story_repo,
        channel_ttl: float = CHANNEL_TTL_SECONDS,
        estimator: JobDurationEstimator | None = None,
        llm_calls=None,
    ) -> None:
        self._bus = bus
        self._jobs = job_repo
        self._estimator = estimator or JobDurationEstimator(job_repo)
        self._stories = story_repo
        self._llm_calls = llm_calls  # Spec-740 B: las llamadas del job, con su relato
        self._channel_ttl = channel_ttl
        self._tasks: dict[UUID, asyncio.Task] = {}
        self._cancel_reasons: dict[UUID, str] = {}
        self._titles: dict[UUID, str] = {}
        self._lock = asyncio.Lock()

    # ── API pública ──────────────────────────────────────────────────────────

    async def submit(
        self,
        story: Story,
        kind: JobKind,
        run: JobRunner,
        *,
        params: dict | None = None,
        regenerate: bool = False,
    ) -> Job:
        """Crea el job y lo lanza en background.

        Args:
            regenerate: limpia los artefactos de la generación anterior
                (Spec-216) dentro del job, antes de correr el pipeline.

        Raises:
            JobAlreadyActiveError: la historia ya tiene un job activo.
        """
        structure = getattr(story, "structure", DEFAULT_STRUCTURE)  # dobles de prueba sin el campo
        if not settings.structure_enabled(structure):
            raise StructureDisabledError(structure)
        params = {
            **(params or {}),
            "structure": structure,  # Spec-650: la estimación se separa por largo
            **await self._estimate_params(kind, structure),
            # Spec-830: un job que sabe cuánto va a tardar (el video de la Calabaza) lo trae.
            **{k: v for k, v in (params or {}).items() if k == "estimated_seconds"},
        }
        async with self._lock:
            active = await self._jobs.get_active_for_story(story.id)
            if active is not None:
                raise JobAlreadyActiveError(active.id)
            job = Job(
                story_id=story.id, kind=kind, params=params, total_beats=_total_beats(story, kind)
            )
            try:
                await self._jobs.create(job)
            except sqlite3.IntegrityError:
                # Índice único parcial: otro productor ganó la carrera.
                active = await self._jobs.get_active_for_story(story.id)
                raise JobAlreadyActiveError(active.id if active else None) from None
            self._titles[job.id] = story.title
            self._publish_global(StreamEventType.JOB_STARTED, job)
            self._tasks[job.id] = asyncio.create_task(
                self._run(job, story, run, regenerate), name=f"job:{job.id}"
            )
        return job

    async def estimates(self, structure: str = DEFAULT_STRUCTURE) -> dict[str, dict]:
        """Duración estimada de cada tipo de job con el perfil activo (Spec-510), para
        una historia de ese largo (Spec-650)."""
        profile = settings.profile_for(structure) or settings.active_profile_name
        return {
            kind.value: (await self._estimator.estimate(kind, profile, structure)).as_dict()
            for kind in JobKind
        }

    async def _estimate_params(self, kind: JobKind, structure: str = DEFAULT_STRUCTURE) -> dict:
        """Perfil y duración estimada que el job lleva en `params` (Spec-510).

        Una falla del estimador no impide lanzar el job: queda sin estimación.
        """
        profile = settings.profile_for(structure)  # Spec-740 D2: el del largo de la historia
        try:
            estimate = await self._estimator.estimate(kind, profile, structure)
        except Exception:  # noqa: BLE001
            logger.exception("[JOB] No se pudo estimar la duración (%s)", kind.value)
            return {"profile": profile}
        return {"profile": profile, "estimated_seconds": estimate.seconds}

    async def cancel(self, job_id: UUID, reason: str | None = None) -> bool:
        """Cancela un job en curso y espera a que quede `failed`.

        Returns:
            False si el job no está corriendo en este proceso.
        """
        task = self._tasks.get(job_id)
        if task is None or task.done():
            return False
        self._cancel_reasons[job_id] = reason or message("job.cancelada")
        task.cancel()
        await asyncio.wait({task})
        return True

    async def wait(self, job_id: UUID) -> None:
        """Espera a que el job termine (no-op si no está corriendo)."""
        task = self._tasks.get(job_id)
        if task is not None:
            await asyncio.wait({task})

    def is_running(self, job_id: UUID) -> bool:
        task = self._tasks.get(job_id)
        return task is not None and not task.done()

    async def shutdown(self) -> None:
        """Cierre del proceso: los jobs vivos quedan `failed` ("interrumpida")."""
        await asyncio.gather(
            *(self.cancel(job_id, message("job.interrumpida")) for job_id in list(self._tasks))
        )

    async def snapshot(self) -> StreamEvent:
        """Jobs activos + terminados hace menos de `RECENT_WINDOW` (canal global)."""
        active = await self._jobs.list_active()
        recent = await self._jobs.list_recent(since=now_argentina() - RECENT_WINDOW)
        return StreamEvent(
            event=StreamEventType.SNAPSHOT,
            data={
                "active": [await self._payload_for(job) for job in active],
                "recent": [await self._payload_for(job) for job in recent],
            },
        )

    # ── Ejecución ────────────────────────────────────────────────────────────

    async def _run(self, job: Job, story: Story, run: JobRunner, regenerate: bool) -> None:
        channel = job_channel(job.id)
        use_profile(job.params.get("profile"))  # Spec-740 D2: el perfil de su largo
        llm_context.enter_job(job.id, story.id)  # Spec-740
        status, error, narrative_id = JobStatus.FAILED, message("job.sin_resultado"), None
        try:
            job.started_at = await self._jobs.mark_running(job.id)
            job.status = JobStatus.RUNNING
            if regenerate:
                await self._stories.clear_story_artifacts(story.id)

            finished = False
            async for event in run():
                self._bus.publish(channel, event)
                data = event.data if isinstance(event.data, dict) else {}
                if event.event == StreamEventType.STATUS and data.get("stage"):
                    await self._record_progress(job, data)
                elif event.event == StreamEventType.DONE:
                    status, error, narrative_id = JobStatus.DONE, None, data.get("narrative_id")
                    finished = True
                elif event.event == StreamEventType.ERROR:
                    status, error = JobStatus.FAILED, data.get("msg") or message("job.error")
                    finished = True
            if not finished:
                self._publish_error(channel, message("job.sin_resultado"))
        except asyncio.CancelledError:
            error = self._cancel_reasons.pop(job.id, message("job.cancelada"))
            status = JobStatus.FAILED
            self._publish_error(channel, error, cancelled=True)
            # Solo una generación completa deja la historia a medias; cancelar la
            # regeneración de un acto no invalida la historia ya generada.
            if job.kind == JobKind.FULL_GENERATION:
                await self._stories.update_status(story.id, StoryStatus.FAILED.value)
        except Exception as exc:  # noqa: BLE001 — cualquier fallo deja el job en failed
            logger.exception("[JOB] Falló el job %s", job.id)
            status, error = JobStatus.FAILED, str(exc)
            self._publish_error(channel, error)
        finally:
            await self._finish(job, status, error, narrative_id)

    async def _record_progress(self, job: Job, data: dict) -> None:
        stage = JobStage(data["stage"])
        beat = data.get("beat")
        total = data.get("total_beats")
        if (stage, beat) == (job.stage, job.beat):
            return
        job.stage, job.beat = stage, beat
        if total is not None:
            job.total_beats = total
        await self._jobs.update_progress(job.id, stage, beat, total_beats=total)
        self._publish_global(StreamEventType.JOB_PROGRESS, job)

    async def _finish(
        self, job: Job, status: JobStatus, error: str | None, narrative_id: str | None
    ) -> None:
        """Cierre del job. No debe fallar: siempre publica el evento final y agenda el TTL."""
        parsed_narrative_id = _parse_uuid(narrative_id)
        if narrative_id and parsed_narrative_id is None:
            logger.warning("[JOB] narrative_id inválido en job %s: %r", job.id, narrative_id)
        try:
            job.finished_at = await self._jobs.finish(
                job.id, status, error=error, narrative_id=parsed_narrative_id
            )
        except Exception:  # noqa: BLE001 — el evento global sale igual
            logger.exception("[JOB] No se pudo persistir el final del job %s", job.id)
            job.finished_at = now_argentina()
        if parsed_narrative_id and self._llm_calls is not None:
            try:
                await self._llm_calls.link_narrative(job.id, parsed_narrative_id)
            except Exception:  # noqa: BLE001 — B4: el registro nunca corta el cierre
                logger.exception("[JOB] No se pudieron enlazar las llamadas del job %s", job.id)
        job.status, job.error, job.narrative_id = status, error, parsed_narrative_id
        self._publish_global(
            StreamEventType.JOB_DONE if status == JobStatus.DONE else StreamEventType.JOB_FAILED,
            job,
        )
        self._tasks.pop(job.id, None)
        asyncio.get_running_loop().call_later(
            self._channel_ttl, self._bus.drop, job_channel(job.id)
        )

    # ── Eventos ──────────────────────────────────────────────────────────────

    def _publish_error(self, channel: str, msg: str, cancelled: bool = False) -> None:
        data: dict = {"msg": msg}
        if cancelled:
            data["cancelled"] = True
        self._bus.publish(channel, StreamEvent(event=StreamEventType.ERROR, data=data))

    def _publish_global(self, event_type: StreamEventType, job: Job) -> None:
        payload = self._payload(job, self._titles.get(job.id, ""))
        self._bus.publish(GLOBAL_CHANNEL, StreamEvent(event=event_type, data=payload))

    async def payload(self, job: Job) -> dict:
        """Payload público de un job (el mismo de los eventos `job_*`)."""
        return await self._payload_for(job)

    async def _payload_for(self, job: Job) -> dict:
        title = self._titles.get(job.id)
        if title is None:
            story = await self._stories.get_by_id(job.story_id)
            title = story.title if story else ""
        return self._payload(job, title)

    @staticmethod
    def _payload(job: Job, title: str) -> dict:
        return {
            "job_id": str(job.id),
            "story_id": str(job.story_id),
            "title": title,
            "kind": job.kind.value,
            "status": job.status.value,
            "stage": job.stage.value if job.stage else None,
            "beat": job.beat,
            "total_beats": job.total_beats,
            "narrative_id": str(job.narrative_id) if job.narrative_id else None,
            "error": job.error,
            "params": job.params,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
            "elapsed_seconds": job.elapsed_seconds(),
        }


def _total_beats(story: Story, kind: JobKind) -> int | None:
    """Spec-650: los jobs que escriben actos saben desde el principio cuántos son (la
    banda y la sala no muestran «Acto 1 de 5» en un relato corto)."""
    if kind not in (JobKind.FULL_GENERATION, JobKind.REGENERATE_VOZ):
        return None
    structure = getattr(story, "structure", DEFAULT_STRUCTURE)  # dobles de prueba sin el campo
    return BeatSpecRepository().estructura(structure).num_actos
