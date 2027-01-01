"""La copia de cada semana, desde el inicio (Spec-990 §4.1).

- `GET /respaldo` → qué mostrar (`Aviso`).
- `POST /respaldo` → la pide. Si alguien ya la hizo o se está haciendo, lo dice y no hace otra.

`vigilar()` corre con el sitio: mira los archivos cada segundo y manda lo que cambia al canal
global (evento `respaldo`).
"""

import asyncio
import contextlib
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException

from src.application.services.event_bus import GLOBAL_CHANNEL
from src.application.services.respaldo.aviso import Aviso, mirar, pedir
from src.config import settings
from src.domain.streaming import StreamEvent, StreamEventType
from src.messages import message
from src.presentation.runtime import event_bus

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/respaldo", tags=["respaldo"])


def carpeta() -> Path:
    return Path(settings.database_url.split("///", 1)[-1]).parent / "respaldo"


@router.get("", response_model=Aviso)
async def ver() -> Aviso:
    return mirar(carpeta())


@router.post("", response_model=Aviso)
async def hacer() -> Aviso:
    try:
        return pedir(carpeta())
    except OSError as e:
        raise HTTPException(503, message("respaldo.no_se_pudo_pedir")) from e


async def vigilar(cada_s: float = 1) -> None:
    antes = mirar(carpeta())
    while True:
        await asyncio.sleep(cada_s)
        with contextlib.suppress(OSError):
            ahora = mirar(carpeta())
            if ahora != antes:
                antes = ahora
                event_bus.publish(
                    GLOBAL_CHANNEL,
                    StreamEvent(event=StreamEventType.RESPALDO, data=ahora.model_dump()),
                )
