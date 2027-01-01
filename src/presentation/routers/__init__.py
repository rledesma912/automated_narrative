"""Package for routers."""

from src.presentation.routers.authoring_router import router as authoring_router
from src.presentation.routers.beat_router import router as beat_router
from src.presentation.routers.calabaza_router import router as calabaza_router
from src.presentation.routers.catalog_router import router as catalog_router
from src.presentation.routers.events_router import router as events_router
from src.presentation.routers.ideas_router import router as ideas_router
from src.presentation.routers.job_router import router as job_router
from src.presentation.routers.narrative_router import router as narrative_router
from src.presentation.routers.respaldo_router import router as respaldo_router
from src.presentation.routers.story_router import router as story_router
from src.presentation.routers.stream_router import router as stream_router
from src.presentation.routers.tablero_router import router as tablero_router
from src.presentation.routers.thumbnail_router import router as thumbnail_router
from src.presentation.routers.video_router import router as video_router

__all__ = [
    "authoring_router",
    "calabaza_router",
    "story_router",
    "beat_router",
    "catalog_router",
    "events_router",
    "ideas_router",
    "respaldo_router",
    "job_router",
    "narrative_router",
    "stream_router",
    "video_router",
    "tablero_router",
    "thumbnail_router",
]
