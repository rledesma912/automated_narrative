"""Cliente del muñeco (Spec-910 P4): el servicio de la PC que arma con Blender la guía de una toma."""

import base64
from pathlib import Path
from typing import Protocol

import httpx

from src.config import settings
from src.messages import message


class MunecoError(RuntimeError):
    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.detalle = detalle


class MunecoPort(Protocol):
    async def guia(self, hojita: dict, voz: Path, cuadros: int, destino: Path) -> Path: ...


class MunecoClient:
    def __init__(self, url: str | None = None, espera_s: float = 900):
        self.url = (url or settings.muneco_url).rstrip("/")
        self.espera_s = espera_s

    async def guia(self, hojita: dict, voz: Path, cuadros: int, destino: Path) -> Path:
        """El video de profundidad de la toma (8k + 1 cuadros), en `destino`."""
        pedido = {
            "hojita": hojita,
            "voz": base64.b64encode(voz.read_bytes()).decode(),
            "cuadros": cuadros,
        }
        try:
            async with httpx.AsyncClient(base_url=self.url, timeout=self.espera_s) as h:
                r = await h.post("/guia", json=pedido)
        except httpx.HTTPError as e:
            raise MunecoError(message("calabaza.sin_muneco"), repr(e)) from None
        if r.status_code != 200:
            raise MunecoError(message("calabaza.error_muneco"), r.text[:1500])
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_suffix(".tmp")
        tmp.write_bytes(r.content)
        tmp.replace(destino)
        return destino
