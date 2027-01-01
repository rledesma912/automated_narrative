"""FastAPI application entrypoint."""

import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from src.application.services.calabaza.banco import banco
from src.config import settings
from src.infrastructure.database.connection import init_db
from src.infrastructure.database.repositories.job_repository import SQLJobRepository
from src.infrastructure.database.repositories.story_repository import SQLStoryRepository
from src.messages import message
from src.presentation.routers import (
    authoring_router,
    beat_router,
    calabaza_router,
    catalog_router,
    events_router,
    ideas_router,
    job_router,
    narrative_router,
    respaldo_router,
    story_router,
    stream_router,
    tablero_router,
    thumbnail_router,
    video_router,
)
from src.presentation.routers.respaldo_router import vigilar
from src.presentation.runtime import job_manager
from src.presentation.validation import validation_handler


@asynccontextmanager
async def lifespan(_app: FastAPI):
    banco()  # Spec-910: un movimiento mal escrito se ve al arrancar, no con Lucas esperando
    await init_db()
    await SQLStoryRepository().recover_processing_stories()
    await SQLJobRepository().recover_interrupted(message("job.interrumpida"))
    vigia = asyncio.create_task(vigilar())  # Spec-990
    yield
    vigia.cancel()
    await job_manager.shutdown()


app = FastAPI(
    title="NarrativeForge API",
    version="1.0.0",
    description="Sistema de generación granular de relatos de terror",
    lifespan=lifespan,
)

# Spec-760 A4: un texto o una lista de más se rechaza con un mensaje que se entiende.
app.add_exception_handler(RequestValidationError, validation_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(story_router, prefix="/api/v1")
app.include_router(beat_router, prefix="/api/v1")
app.include_router(narrative_router, prefix="/api/v1")
app.include_router(stream_router, prefix="/api/v1")
app.include_router(job_router, prefix="/api/v1")
app.include_router(events_router, prefix="/api/v1")
app.include_router(catalog_router, prefix="/api/v1")
app.include_router(authoring_router, prefix="/api/v1")
app.include_router(video_router, prefix="/api/v1")
app.include_router(thumbnail_router, prefix="/api/v1")
app.include_router(calabaza_router, prefix="/api/v1")  # Spec-830
app.include_router(ideas_router, prefix="/api/v1")  # Spec-980
app.include_router(respaldo_router, prefix="/api/v1")  # Spec-990
# Spec-795: el tablero es para prototipos y pruebas; vive solo en dev (`TABLERO=on` lo prende igual).
if settings.env == "dev" or os.getenv("TABLERO") == "on":
    app.include_router(tablero_router, prefix="/api/v1")


@app.get("/")
async def root():
    return {"status": "ok", "service": "NarrativeForge"}
