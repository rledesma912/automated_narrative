"""El video de la Calabaza, paso por paso (Spec-830): lo que corre el job `calabaza_video`.

Pasos (los pide Lucas con un botón, nunca solos):
- `voz`: la voz del texto (solo las oraciones nuevas) y el plan de tomas. Sin GPU de ComfyUI.
- `tomas`: la voz si hace falta y las tomas que faltan («Armar las tomas» y «Seguir armando»).
- `toma`: una toma más para un tramo («Otra toma»).
- `armar`: el MP4 y el zip para DaVinci con las elegidas.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

from src.application.services.calabaza import montaje, plan, tomas, voz
from src.application.services.calabaza.config import (
    CUALES,
    Biblioteca,
    Config,
    biblioteca,
    carpeta_de,
    config,
)
from src.application.services.calabaza.estado import Estado
from src.application.services.gpu import esperar_gpu
from src.domain.jobs import JobStage
from src.infrastructure.adapters.audiogen.client import AudiogenPort
from src.infrastructure.adapters.comfy.client import ComfyError
from src.messages import message

PASOS = ("voz", "tomas", "toma", "armar")


@dataclass
class Paso:
    stage: JobStage
    beat: int | None = None
    total: int | None = None


def _para_lucas(e: ComfyError) -> ComfyError:
    if str(e) == message("miniatura.sin_comfy"):
        return ComfyError(message("calabaza.sin_comfy"), e.detalle)
    if str(e).startswith(message("calabaza.error_comfy", detalle="")[:20]):
        return e
    return ComfyError(message("calabaza.error_comfy", detalle=str(e)), e.detalle)


class VideoCalabaza:
    def __init__(
        self,
        comfy,
        audiogen: AudiogenPort,
        cfg: Config | None = None,
        bib: Biblioteca | None = None,
    ):
        self.comfy = comfy
        self.audiogen = audiogen
        self.cfg = cfg or config()
        self._bib = bib

    @property
    def bib(self) -> Biblioteca:
        if self._bib is None:
            self._bib = biblioteca()
        return self._bib

    async def correr(
        self,
        narrative_id: str,
        cual: str,
        paso: str,
        texto: str,
        titulo: str,
        slug: str,
        tramo: int | None = None,
    ) -> AsyncIterator[Paso]:
        if cual not in CUALES:
            raise ValueError(message("calabaza.cual_invalido"))
        if paso not in PASOS:
            raise ValueError(message("calabaza.paso_invalido", paso=paso))
        if not texto.strip():
            raise ValueError(message("calabaza.sin_texto", cual=cual))
        carpeta = carpeta_de(narrative_id, cual)
        estado = Estado.leer(carpeta)

        def guardar() -> None:
            estado.guardar(carpeta)

        cfg, bib = self.cfg, self.bib
        if paso in ("voz", "tomas"):
            if not voz.al_dia(estado, texto):
                yield Paso(JobStage.CALABAZA_VOZ)
                await voz.hacer(estado, texto, cual, carpeta, cfg, self.audiogen)
            await asyncio.to_thread(plan.planificar, estado, cual, carpeta, cfg, bib)
            guardar()
            if paso == "voz":
                return
        elif not voz.al_dia(estado, texto):
            raise ValueError(
                message("calabaza.texto_cambio") if estado.voz else message("calabaza.falta_voz")
            )

        if paso == "armar":
            if estado.faltan_elegir():
                raise ValueError(
                    message("calabaza.faltan_elegir", cantidad=len(estado.faltan_elegir()))
                )
            yield Paso(JobStage.CALABAZA_ARMANDO)
            estado.armado = await asyncio.to_thread(
                montaje.armar, estado, carpeta, cfg, bib, cual, titulo, slug
            )
            guardar()
            return

        if paso == "toma":
            elegido = next((t for t in estado.tramos if t.n == tramo), None)
            if elegido is None:
                raise ValueError(message("calabaza.tramo_inexistente", n=tramo))
            pendientes = [elegido]
        else:
            pendientes = estado.faltan_tomas(cfg.tomas.por_tramo, cfg.tomas.intentos)
        if not pendientes:
            return
        try:
            async for _ in esperar_gpu(
                self.comfy,
                cfg.tomas.vram_necesaria_mb,
                cfg.tomas.espera_gpu_s,
                lambda: ComfyError(message("calabaza.gpu_ocupada")),
            ):
                yield Paso(JobStage.ESPERANDO_GPU)
            for i, t in enumerate(pendientes, start=1):
                yield Paso(JobStage.CALABAZA_TOMAS, i, len(pendientes))
                if paso == "toma":
                    await tomas.otra(self.comfy, estado, t, carpeta, cfg, bib, guardar)
                else:
                    await tomas.completar(self.comfy, estado, t, carpeta, cfg, bib, guardar)
        except ComfyError as e:
            raise _para_lucas(e) from None
        finally:
            guardar()
            await self.comfy.liberar()


# ── lo que tarda (Spec-510) ──────────────────────────────────────────────────


def estimar(paso: str, texto: str, estado: Estado, cfg: Config | None = None) -> int:
    """Segundos estimados del paso, con lo que ya está hecho (las tomas que se reusan no cuentan)."""
    cfg = cfg or config()
    e = cfg.estimado
    palabras = len(texto.split())
    al_dia = voz.al_dia(estado, texto)
    seg_voz = estado.voz_dura if al_dia else palabras * 0.5
    t_voz = 0 if al_dia else e.voz_base_s + e.voz_por_palabra_s * palabras
    if paso == "voz":
        return int(t_voz or 5)
    if paso == "armar":
        return int(e.armar_s)
    if paso == "toma":
        tramo = seg_voz / max(1, len(estado.tramos) or 1)
        return int(e.carga_modelo_s + e.toma_base_s + e.toma_por_segundo_s * tramo * 1.5)
    if al_dia and estado.tramos:
        falta = estado.faltan_tomas(cfg.tomas.por_tramo, cfg.tomas.intentos)
        segundos = sum(t.dura * (cfg.tomas.por_tramo - estado.de(t).sirven()) for t in falta)
        tomas_n = sum(cfg.tomas.por_tramo - estado.de(t).sirven() for t in falta)
    else:
        segundos = seg_voz * cfg.tomas.por_tramo
        tomas_n = max(1, round(seg_voz / 3.5)) * cfg.tomas.por_tramo
    if tomas_n == 0:
        return int(t_voz or 5)
    return int(t_voz + e.carga_modelo_s + e.toma_base_s * tomas_n + e.toma_por_segundo_s * segundos)


def leer_estado(narrative_id: str, cual: str) -> tuple[Estado, Path]:
    carpeta = carpeta_de(narrative_id, cual)
    return Estado.leer(carpeta), carpeta
