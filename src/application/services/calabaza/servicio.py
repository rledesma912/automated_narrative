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

from src.application.services.calabaza import montaje, movimientos, plan, tomas, voz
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
from src.domain.interfaces import LLMProvider
from src.domain.jobs import JobStage
from src.infrastructure.adapters.audiogen.client import AudiogenError, AudiogenPort
from src.infrastructure.adapters.comfy.client import ComfyError
from src.infrastructure.adapters.muneco.client import MunecoClient, MunecoPort
from src.infrastructure.adapters.whisper.client import WhisperClient, WhisperPort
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
        muneco: MunecoPort | None = None,
        whisper: WhisperPort | None = None,
        llm: LLMProvider | None = None,
    ):
        self.muneco = muneco or MunecoClient()
        self.whisper = whisper or WhisperClient()
        self.llm = llm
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

        if paso in ("voz", "tomas") and not estado.metodo and not estado.tomas:
            # Spec-910: lo que arranca de cero; lo ya hecho sigue como estaba.
            estado.metodo = "banco"
        cfg, bib = self.cfg.para(estado.metodo), self.bib
        if paso in ("voz", "tomas"):
            if not voz.al_dia(estado, texto):
                yield Paso(JobStage.CALABAZA_VOZ)
                # ComfyUI retiene la placa después de trabajar, y la voz no entra (Spec-910).
                try:
                    async for _ in esperar_gpu(
                        self.comfy,
                        cfg.voz.vram_necesaria_mb,
                        cfg.tomas.espera_gpu_s,
                        lambda: AudiogenError(message("calabaza.gpu_ocupada")),
                        cada_s=3,
                    ):
                        yield Paso(JobStage.ESPERANDO_GPU)
                except (ComfyError, ConnectionError):
                    pass  # apagado, no retiene nada
                yield Paso(JobStage.CALABAZA_VOZ)
                antes = {o.hash for o in estado.oraciones}
                await voz.hacer(estado, texto, cual, carpeta, cfg, self.audiogen)
                estado.tramos = []  # eran los del texto anterior: el plan se arma abajo
                if not estado.metodo and not antes & {o.hash for o in estado.oraciones}:
                    # No queda ninguna frase de antes: no hay tomas que cuidar (Spec-920).
                    estado.metodo = "banco"
                    cfg = self.cfg.para(estado.metodo)
                guardar()
            if estado.metodo == "banco":
                yield Paso(JobStage.CALABAZA_MOVIMIENTOS)
                await self._movimientos(estado, narrative_id, cual, carpeta, cfg)
            else:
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
            if estado.metodo == "banco":
                # Todos los muñecos primero: después, LTX se queda con la placa.
                for i, t in enumerate(pendientes, start=1):
                    if not tomas.guia_del_muneco(t, carpeta).exists():
                        yield Paso(JobStage.CALABAZA_GUIA, i, len(pendientes))
                        await tomas.mover_muneco(self.muneco, estado, t, carpeta, cfg)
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

    async def _movimientos(
        self, estado: Estado, narrative_id: str, cual: str, carpeta: Path, cfg: Config
    ) -> None:
        """Cuándo cae cada palabra, qué movimiento va en cada frase y el plan de tomas."""
        nuevas = [o for o in estado.oraciones if o.hash not in estado.escuchadas]
        try:
            for o in nuevas:
                estado.escuchadas[o.hash] = await self.whisper.palabras(carpeta / o.archivo)
        finally:
            if nuevas:
                await self.whisper.soltar()
        plan.frases(estado, cual, carpeta, cfg)
        await movimientos.elegir(
            estado, cual, self.llm, ultimos_movimientos(narrative_id, cual, carpeta)
        )
        plan.planificar_banco(estado, cual, carpeta, cfg, self.bib)


def ultimos_movimientos(narrative_id: str, cual: str, carpeta: Path) -> set[str]:
    """Los del último intro (u outro) de otro relato: para no repetir de un episodio al otro."""
    otros = [
        p
        for p in carpeta.parent.parent.glob(f"*/{cual}/estado.json")
        if p.parent.parent.name != str(narrative_id)
    ]
    for p in sorted(otros, key=lambda p: p.stat().st_mtime, reverse=True):
        usados = {f.movimiento for f in Estado.leer(p.parent).frases if f.movimiento}
        if usados:
            return usados
    return set()


def cambiar_movimiento(estado: Estado, n: int, clave: str, cual: str, carpeta: Path) -> None:
    """«Cambiar»: Lucas elige otro movimiento para la frase. Sus tomas de antes no se borran: si
    vuelve al de antes, están. Si otra frase ya lo usaba, puede repetirse: decide él."""
    if estado.metodo != "banco" or not 1 <= n <= len(estado.frases):
        raise ValueError(message("calabaza.tramo_inexistente", n=n))
    f = estado.frases[n - 1]
    plano = movimientos.plano_de(n - 1, len(estado.frases), cual)
    if clave not in movimientos.posibles(plano, f.dura):
        raise ValueError(message("calabaza.movimiento_invalido"))
    f.movimiento = clave
    plan.planificar_banco(estado, cual, carpeta, config().para(estado.metodo), biblioteca())


# ── lo que tarda (Spec-510) ──────────────────────────────────────────────────


def estimar(paso: str, texto: str, estado: Estado, cfg: Config | None = None) -> int:
    """Segundos estimados del paso, con lo que ya está hecho (las tomas que se reusan no cuentan)."""
    metodo = estado.metodo or ("" if estado.tomas else "banco")
    cfg = (cfg or config()).para(metodo)
    e = cfg.estimado
    muneco = e.guia_por_segundo_s if metodo == "banco" else 0.0
    palabras = len(texto.split())
    al_dia = voz.al_dia(estado, texto)
    seg_voz = estado.voz_dura if al_dia else palabras * 0.5
    t_voz = 0 if al_dia else e.voz_base_s + e.voz_por_palabra_s * palabras
    if metodo == "banco" and not al_dia:
        t_voz += e.movimientos_s
    if paso == "voz":
        return int(t_voz or 5)
    if paso == "armar":
        return int(e.armar_s)
    if paso == "toma":
        tramo = seg_voz / max(1, len(estado.tramos) or 1)
        return int(
            e.carga_modelo_s + e.toma_base_s + e.toma_por_segundo_s * tramo * 1.5 + muneco * tramo
        )
    if al_dia and estado.tramos:
        falta = estado.faltan_tomas(cfg.tomas.por_tramo, cfg.tomas.intentos)
        segundos = sum(t.dura * (cfg.tomas.por_tramo - estado.de(t).sirven()) for t in falta)
        tomas_n = sum(cfg.tomas.por_tramo - estado.de(t).sirven() for t in falta)
    else:
        segundos = seg_voz * cfg.tomas.por_tramo
        tomas_n = max(1, round(seg_voz / 3.5)) * cfg.tomas.por_tramo
    if tomas_n == 0:
        return int(t_voz or 5)
    return int(
        t_voz
        + e.carga_modelo_s
        + e.toma_base_s * tomas_n
        + (e.toma_por_segundo_s + muneco) * segundos
    )


def leer_estado(narrative_id: str, cual: str) -> tuple[Estado, Path]:
    carpeta = carpeta_de(narrative_id, cual)
    return Estado.leer(carpeta), carpeta
