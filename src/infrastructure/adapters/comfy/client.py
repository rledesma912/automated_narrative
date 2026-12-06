"""Cliente de ComfyUI (Spec-790 T2, E0): subir, encolar, esperar, bajar, liberar.

Una llamada = una sola tarea (D15). Espera por *polling* de `/history` (E0: anda igual que el
WebSocket y es más simple). Los errores llegan como `ComfyError` con el mensaje para la pantalla
y el detalle técnico aparte.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from pathlib import Path
from typing import Protocol

import httpx

from src.config import settings
from src.messages import message

WORKFLOWS = Path("config/miniatura/workflows")


class ComfyError(RuntimeError):
    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.detalle = detalle


class ComfyPort(Protocol):
    """Lo que el arnés necesita de ComfyUI (el real o el de los tests)."""

    async def vram_libre_mb(self) -> float: ...
    async def correr(
        self, receta: str, valores: dict, entradas: dict[str, Path], destino: Path
    ) -> Path: ...
    async def liberar(self) -> None: ...


class ComfyVideoPort(ComfyPort, Protocol):
    """Spec-830: lo que el video de la Calabaza necesita (sube audio, baja un video)."""

    async def correr_video(
        self, receta: str, valores: dict, entradas: dict[str, Path], destino: Path, carpeta: Path
    ) -> Path: ...


def cargar_workflow(receta: str, carpeta: Path = WORKFLOWS) -> tuple[dict, dict]:
    import yaml

    base = carpeta / receta
    grafo = json.loads((base / "workflow.api.json").read_text(encoding="utf-8"))
    params = yaml.safe_load((base / "params.yaml").read_text(encoding="utf-8"))["params"]
    for nombre, p in params.items():
        if str(p["node"]) not in grafo:
            raise ComfyError(
                message(
                    "miniatura.error_comfy",
                    detalle=message(
                        "miniatura.falta_nodo", receta=receta, nodo=p["node"], nombre=nombre
                    ),
                )
            )
    return grafo, params


def llenar(grafo: dict, params: dict, valores: dict) -> dict:
    g = json.loads(json.dumps(grafo))
    for nombre, valor in valores.items():
        p = params[nombre]
        g[str(p["node"])]["inputs"][p["input"]] = valor
    return g


class ComfyClient:
    def __init__(self, url: str | None = None, timeout: float = 900):
        self.url = (url or settings.comfy_url).rstrip("/")
        self.timeout = timeout
        self.client_id = str(uuid.uuid4())

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.url, timeout=60)

    async def _get(self, ruta: str, **kw) -> httpx.Response:
        try:
            async with self._http() as h:
                r = await h.get(ruta, **kw)
        except httpx.HTTPError as e:
            raise ComfyError(message("miniatura.sin_comfy"), repr(e)) from None
        r.raise_for_status()
        return r

    async def vram_libre_mb(self) -> float:
        d = (await self._get("/system_stats", timeout=5)).json()["devices"][0]
        return d["vram_free"] / 2**20

    async def subir(self, ruta: Path, subcarpeta: str = "spec790", tipo: str = "image/png") -> str:
        try:
            async with self._http() as h:
                with ruta.open("rb") as f:
                    r = await h.post(
                        "/upload/image",
                        files={"image": (f"{uuid.uuid4().hex[:8]}_{ruta.name}", f, tipo)},
                        data={"subfolder": subcarpeta, "overwrite": "true"},
                        timeout=120,  # Spec-830: el audio de una toma tarda más que un boceto
                    )
        except httpx.HTTPError as e:
            raise ComfyError(message("miniatura.sin_comfy"), repr(e)) from None
        r.raise_for_status()
        d = r.json()
        return f"{d['subfolder']}/{d['name']}" if d.get("subfolder") else d["name"]

    async def liberar(self) -> None:
        try:
            async with self._http() as h:
                await h.post("/free", json={"unload_models": True, "free_memory": True})
        except httpx.HTTPError:
            pass

    async def _esperar(self, receta: str, prompt_id: str) -> dict:
        inicio = time.monotonic()
        while True:
            hist = (await self._get(f"/history/{prompt_id}")).json().get(prompt_id)
            if hist:
                st = hist.get("status", {})
                if st.get("status_str") == "error":
                    raise ComfyError(
                        message("miniatura.error_comfy", detalle=receta), json.dumps(st)[:800]
                    )
                if st.get("completed") or hist.get("outputs"):
                    break
            if time.monotonic() - inicio > self.timeout:
                raise ComfyError(
                    message(
                        "miniatura.error_comfy",
                        detalle=message("miniatura.tardo_demasiado", receta=receta),
                    )
                )
            await asyncio.sleep(1.0)
        return hist

    async def cancelar(self, prompt_id: str) -> None:
        """Saca el pedido de la cola y, si ya estaba corriendo, lo interrumpe."""
        try:
            async with self._http() as h:
                await h.post("/queue", json={"delete": [prompt_id]})
                cola = (await h.get("/queue")).json()
                if any(item[1] == prompt_id for item in cola.get("queue_running", [])):
                    await h.post("/interrupt")
        except httpx.HTTPError:
            pass

    async def correr(
        self, receta: str, valores: dict, entradas: dict[str, Path], destino: Path
    ) -> Path:
        """Corre una receta: sube las entradas (imágenes), llena el grafo, espera y baja la
        primera imagen de salida en `destino`."""
        grafo, params = cargar_workflow(receta)
        for nombre, ruta in entradas.items():
            valores[nombre] = await self.subir(ruta)
        valores.setdefault("prefijo", f"spec790/{receta}")
        g = llenar(grafo, params, valores)
        try:
            async with self._http() as h:
                r = await h.post("/prompt", json={"prompt": g, "client_id": self.client_id})
        except httpx.HTTPError as e:
            raise ComfyError(message("miniatura.sin_comfy"), repr(e)) from None
        if r.status_code != 200:
            raise ComfyError(message("miniatura.error_comfy", detalle=receta), r.text[:800])
        prompt_id = r.json()["prompt_id"]
        try:
            hist = await self._esperar(receta, prompt_id)
        except asyncio.CancelledError:
            await self.cancelar(prompt_id)  # «Cancelar» corta también lo que hace ComfyUI
            raise
        imagenes = [im for out in hist.get("outputs", {}).values() for im in out.get("images", [])]
        if not imagenes:
            raise ComfyError(message("miniatura.error_comfy", detalle=f"{receta}: sin imagen"))
        im = imagenes[0]
        r = await self._get(
            "/view",
            params={
                "filename": im["filename"],
                "subfolder": im.get("subfolder", ""),
                "type": im.get("type", "output"),
            },
        )
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(r.content)
        return destino

    async def correr_video(
        self, receta: str, valores: dict, entradas: dict[str, Path], destino: Path, carpeta: Path
    ) -> Path:
        """Spec-830: como `correr`, con la receta de `carpeta`, las entradas de cualquier tipo
        (imagen y audio) y la primera salida aunque sea un video."""
        grafo, params = cargar_workflow(receta, carpeta)
        for nombre, ruta in entradas.items():
            valores[nombre] = await self.subir(ruta, "spec830", "application/octet-stream")
        g = llenar(grafo, params, valores)
        try:
            async with self._http() as h:
                r = await h.post("/prompt", json={"prompt": g, "client_id": self.client_id})
        except httpx.HTTPError as e:
            raise ComfyError(message("miniatura.sin_comfy"), repr(e)) from None
        if r.status_code != 200:
            raise ComfyError(message("miniatura.error_comfy", detalle=receta), r.text[:800])
        prompt_id = r.json()["prompt_id"]
        try:
            hist = await self._esperar(receta, prompt_id)
        except asyncio.CancelledError:
            await self.cancelar(prompt_id)
            raise
        archivos = [
            a
            for out in hist.get("outputs", {}).values()
            for lista in out.values()
            if isinstance(lista, list)
            for a in lista
            if isinstance(a, dict) and "filename" in a
        ]
        if not archivos:
            raise ComfyError(message("miniatura.error_comfy", detalle=f"{receta}: sin salida"))
        a = archivos[0]
        r = await self._get(
            "/view",
            params={
                "filename": a["filename"],
                "subfolder": a.get("subfolder", ""),
                "type": a.get("type", "output"),
            },
        )
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(r.content)
        return destino
