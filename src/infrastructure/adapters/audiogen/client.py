"""Cliente de audiogen (Spec-830 C1): la voz de la Calabaza, una oración por pedido.

audiogen es otro proyecto (otro contenedor): su API encola un Markdown con su DSL y devuelve el
WAV maestro. Pidiendo una oración por vez, cada una llega por la API y se reusa por el hash de su
texto (principio 4). Los errores llegan como `AudiogenError` con el mensaje para Lucas.
"""

import asyncio
import time
from pathlib import Path
from typing import Protocol

import httpx

from src.config import settings
from src.messages import message

_TERMINADO = ("completed", "done")
_FALLO = ("failed", "error", "cancelled")


class AudiogenError(RuntimeError):
    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.detalle = detalle


class AudiogenPort(Protocol):
    async def decir(self, texto: str, voz: str, motor: str, destino: Path) -> Path: ...


class AudiogenClient:
    def __init__(self, url: str | None = None, espera_s: float = 600, cada_s: float = 1.5):
        self.url = (url or settings.audiogen_url).rstrip("/")
        self.espera_s = espera_s
        self.cada_s = cada_s

    async def decir(self, texto: str, voz: str, motor: str, destino: Path) -> Path:
        md = f"[motor={motor}]\n[voice={voz}]\n{texto.strip()}\n"
        try:
            async with httpx.AsyncClient(base_url=self.url, timeout=60) as h:
                r = await h.post("/jobs", json={"markdown_content": md, "project_name": "calabaza"})
                r.raise_for_status()
                job = r.json()["id"]
                inicio = time.monotonic()
                while True:
                    j = (await h.get(f"/jobs/{job}")).json()
                    if j.get("status") in _FALLO or j.get("failed_segments"):
                        raise AudiogenError(
                            message(
                                "calabaza.error_audiogen", detalle=j.get("error") or j.get("status")
                            ),
                            str(j)[:800],
                        )
                    if j.get("status") in _TERMINADO:
                        break
                    if time.monotonic() - inicio > self.espera_s:
                        raise AudiogenError(
                            message("calabaza.error_audiogen", detalle=f"{self.espera_s:.0f} s")
                        )
                    await asyncio.sleep(self.cada_s)
                audio = await h.get(f"/jobs/{job}/audio", timeout=120)
                audio.raise_for_status()
        except httpx.HTTPError as e:
            raise AudiogenError(message("calabaza.sin_audiogen"), repr(e)) from None
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(audio.content)
        return destino
