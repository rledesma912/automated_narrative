"""Cliente del Whisper local (Spec-880, Spec-910 P4): cuándo cae cada palabra de un audio."""

from pathlib import Path
from typing import Protocol

import httpx

from src.config import settings
from src.messages import message


class WhisperError(RuntimeError):
    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.detalle = detalle


class WhisperPort(Protocol):
    async def palabras(self, audio: Path) -> list[tuple[str, float, float]]: ...

    async def soltar(self) -> None: ...


class WhisperClient:
    def __init__(self, url: str | None = None, espera_s: float = 300):
        self.url = (url or settings.whisper_url).rstrip("/")
        self.espera_s = espera_s

    async def palabras(self, audio: Path) -> list[tuple[str, float, float]]:
        """(palabra, empieza, termina), en segundos."""
        try:
            async with httpx.AsyncClient(base_url=self.url, timeout=self.espera_s) as h:
                r = await h.post(
                    "/transcribir", files={"audio": (audio.name, audio.read_bytes(), "audio/wav")}
                )
                r.raise_for_status()
                return [(p["w"], float(p["i"]), float(p["f"])) for p in r.json()["palabras"]]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise WhisperError(message("calabaza.sin_whisper"), repr(e)) from None

    async def soltar(self) -> None:
        """Libera la placa. Si no atiende, no importa: el modelo se suelta solo."""
        try:
            async with httpx.AsyncClient(base_url=self.url, timeout=30) as h:
                await h.post("/soltar")
        except httpx.HTTPError:
            pass
