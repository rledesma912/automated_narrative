"""El arnés de las miniaturas (Spec-790 D15, Spec-890): Python ordena, ComfyUI hace una cosa por vez.

  textos      la IA escribe cómo es la figura y qué hace, y desde dónde se ve el lugar (sin luz
              ni niebla); solo texto (Spec-820 D1)
  figura      boceto → `boceto_a_imagen` (prompts/personaje.md) → `foto_img2img` → `recortar`
              → PNG con alfa
  lo que tapa la IA nombra las cosas del boceto del lugar → `sam3_texto` las recorta → la IA
              elige en una lámina numerada las que quedan delante (tres veces, gana la mayoría)
  la escena   la IA lee todo junto (también la historia) y dice qué escena entendió, el ambiente
              y dos tomas propias (Spec-960); lo que ella corrigió manda
  5 opciones  dos de su dibujo, dos libres y una mirada propia de la IA. De su dibujo: sus dos
              bocetos juntos sin lo que queda tapado (`bocetos.storyboard`; con la casilla, donde
              dibujó la figura; sin ella, según la plantilla) → `klein_bocetos` (los bocetos y la
              figura hecha) → color → JPG. Las libres (Spec-960 D10) parten de esos mismos
              bocetos juntos, más de cerca o espejados. La mirada propia usa la figura y su lugar.
              A cada foto se le cuentan las cabezas: con una de más, se repite (D12).

La figura y lo que tapa se reusan mientras no cambien sus bocetos ni sus textos (hash). La foto sin
color y la figura visible de cada opción quedan guardadas: cambiar el color o el tono no vuelve a
usar la GPU (`recolorear`).
"""

from __future__ import annotations

import hashlib
import random
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from src.application.services.gpu import esperar_gpu
from src.application.services.miniatura import bocetos, titulo
from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura import textos as textos_
from src.application.services.miniatura.arte import Arte, prompt, texto
from src.application.services.miniatura.arte import arte as cargar_arte
from src.config import settings
from src.domain.interfaces import LLMProvider
from src.domain.jobs import JobStage
from src.domain.thumbnail import (
    Batch,
    ImageTexts,
    Part,
    Scene,
    Thumbnail,
    ThumbnailImage,
    ThumbnailInput,
)
from src.infrastructure.adapters.comfy.client import ComfyError, ComfyPort
from src.messages import message

VRAM_NECESARIA_MB = 9500  # Qwen-Edit 2511: ~10,5 GB de pico en la 3060 de 12 (E1, E4)
ESPERA_GPU_S = 30 * 60
CADA_S = 15


def carpeta_de(story_id: str) -> Path:
    if settings.miniaturas_dir:
        base = Path(settings.miniaturas_dir)
    else:
        raw = settings.database_url.split("///", 1)[-1]
        base = Path(raw).parent / "miniaturas"
    return base / str(story_id)


@dataclass
class Etapa:
    stage: JobStage
    beat: int | None = None
    total: int | None = None


def _hash(*partes: bytes | str) -> str:
    h = hashlib.sha256()
    for p in partes:
        h.update(p if isinstance(p, bytes) else p.encode("utf-8"))
    return h.hexdigest()[:16]


def validar(thumb: Thumbnail, carpeta: Path) -> None:
    i = thumb.input
    if not i.character_sketch or not (carpeta / i.character_sketch).exists():
        raise ValueError(message("miniatura.falta_boceto_personaje"))
    if not i.scene_sketch or not (carpeta / i.scene_sketch).exists():
        raise ValueError(message("miniatura.falta_boceto_escenario"))
    if not i.figure_description.strip():
        raise ValueError(message("miniatura.falta_como_es"))


class Arnes:
    def __init__(
        self,
        comfy: ComfyPort,
        carpeta: Path,
        arte: Arte | None = None,
        llm: LLMProvider | None = None,
        liberar_llm: Callable[[], Awaitable[None]] | None = None,
    ):
        self.comfy = comfy
        self.carpeta = carpeta
        self.arte = arte or cargar_arte()
        self.llm = llm
        # Spec-840: con la IA local (gemma4 en Ollama), el modelo deja la GPU antes de ComfyUI.
        self.liberar_llm = liberar_llm

    # ── los textos (T3.3, Spec-890) ──────────────────────────────────────────────
    async def textos(self, thumb: Thumbnail) -> ImageTexts:
        """La figura, lo que hace y el lugar, escritos por la IA; se reusan mientras no cambien sus
        textos ni sus bocetos. Sin IA (los spikes) van sus descripciones tal cual."""
        i = thumb.input
        bocetos = [self.carpeta / i.character_sketch, self.carpeta / i.scene_sketch]
        h = _hash(
            i.figure_description,
            i.place_description,
            i.figure_action,
            *(b.read_bytes() for b in bocetos),
            texto("ia_sistema"),
            texto("ia_pedido"),
            texto("ia_lugar"),
            "textos-890",
        )
        if thumb.texts and thumb.texts.input_hash == h:
            return thumb.texts
        if self.llm is None:
            thumb.texts = ImageTexts(
                personaje=i.figure_description,
                accion=i.figure_action,
                lugar=i.place_description,
                input_hash=h,
            )
        else:
            thumb.texts = await textos_.separar(self.llm, i, h, bocetos)
        return thumb.texts

    # ── la escena (Spec-960 D8) ──────────────────────────────────────────────────
    async def escena(self, thumb: Thumbnail, historia: str) -> Scene:
        """Qué escena quiso contar, leyendo todo junto; se reusa mientras no cambie nada de eso.
        Lo que ella corrigió (`scene_text`) va en el pedido y manda."""
        if self.llm is None:
            return thumb.scene or Scene()
        i = thumb.input
        bocetos_ = [self.carpeta / i.character_sketch, self.carpeta / i.scene_sketch]
        luz = self.arte.luces[self.arte.luz_valida(i.light)]
        pedido = textos_.pedido_de_escena(i, f"{luz.nombre}. {luz.ayuda}.", historia)
        h = _hash(pedido, texto("ia_escena"), *(b.read_bytes() for b in bocetos_))
        if thumb.scene is None or thumb.scene.input_hash != h:
            thumb.scene = await textos_.leer_escena(
                self.llm, i, f"{luz.nombre}. {luz.ayuda}.", historia, h, bocetos_
            )
        return thumb.scene

    # ── lo que tapa a la figura (Spec-890 P1) ────────────────────────────────────
    async def lo_que_tapa(self, thumb: Thumbnail, txt: ImageTexts) -> Image.Image | None:
        """La IA nombra las cosas del lugar, SAM 3 las recorta y la IA elige las que quedan delante
        según su texto (`votos` veces, gana la mayoría). Se reusa mientras no cambien sus textos
        ni sus bocetos. Sin IA, nada la tapa."""
        if self.llm is None:
            return None
        i = thumb.input
        t = self.arte.tapa
        boceto_fig, boceto_lugar = (
            self.carpeta / i.character_sketch,
            self.carpeta / i.scene_sketch,
        )
        h = _hash(
            txt.input_hash,
            texto("ia_nombrar"),
            texto("ia_elegir_tapa"),
            f"tapa-890-{t.cosas}-{t.umbral}-{t.votos}",
        )
        carpeta = self.carpeta / "tapa"
        delante_png = carpeta / "delante.png"
        if txt.tapa_hash == h and delante_png.exists():
            return Image.open(delante_png).convert("L")
        carpeta.mkdir(parents=True, exist_ok=True)
        tam = (self.arte.lienzo.ancho, self.arte.lienzo.alto)
        lugar_png = carpeta / "boceto_lugar.png"
        Image.open(boceto_lugar).convert("RGB").resize(tam).save(lugar_png)
        nombres = await textos_.nombrar(self.llm, i, lugar_png, t.cosas)
        cosas, mascaras = [], []
        for k, nombre in enumerate(nombres):
            m = await self.comfy.correr(
                "sam3_texto",
                {"texto": nombre, "umbral": t.umbral},
                {"boceto": lugar_png},
                carpeta / f"cosa_{k}.png",
            )
            mascara = Image.open(m).convert("L").resize(tam)
            if mascara.point(lambda v: 255 if v > 127 else 0).getbbox():
                cosas.append(nombre)
                mascaras.append(mascara)
        elegidas: list[int] = []
        if mascaras:
            fig, lugar = Image.open(boceto_fig), Image.open(boceto_lugar)
            lamina_jpg, entera_png = carpeta / "lamina.jpg", carpeta / "entera.png"
            bocetos.lamina(lugar, mascaras, bocetos.silueta(fig, tam)).save(lamina_jpg, quality=92)
            bocetos.entera(fig, lugar, None, self.arte).save(entera_png)
            votos = [
                await textos_.elegir(self.llm, i, cosas, lamina_jpg, entera_png)
                for _ in range(t.votos)
            ]
            elegidas = bocetos.mayoria(votos, len(mascaras))
        if self.liberar_llm is not None:  # con la IA local: deja la GPU antes de la foto
            await self.liberar_llm()
        delante = bocetos.delante(mascaras, elegidas, tam)
        delante.save(delante_png)
        txt.cosas, txt.tapan, txt.tapa_hash = cosas, elegidas, h
        return delante

    # ── la GPU por turnos (D10) ──────────────────────────────────────────────────
    async def esperar_gpu(self) -> AsyncIterator[Etapa]:
        async for _ in esperar_gpu(
            self.comfy,
            VRAM_NECESARIA_MB,
            ESPERA_GPU_S,
            lambda: ComfyError(message("miniatura.gpu_ocupada")),
            self.liberar_llm,
            CADA_S,
        ):
            yield Etapa(JobStage.ESPERANDO_GPU)

    # ── las piezas ───────────────────────────────────────────────────────────────
    async def personaje(self, thumb: Thumbnail, semilla: int, desc: str) -> Path:
        i = thumb.input
        boceto = self.carpeta / i.character_sketch
        cambio = self.arte.personaje.cambio_foto
        h = _hash(
            boceto.read_bytes(),
            prompt("personaje", desc),
            prompt("fotografiar_personaje", desc),
            f"personaje-v2-{cambio}",
        )
        previo = thumb.parts.get("personaje")
        if previo and previo.input_hash == h and (self.carpeta / previo.file).exists():
            return self.carpeta / previo.file
        t0 = time.monotonic()
        piezas = self.carpeta / "piezas"
        qwen = await self.comfy.correr(
            "boceto_a_imagen",
            {"prompt": prompt("personaje", desc), "semilla": semilla},
            {"boceto": boceto},
            piezas / "personaje_qwen.png",
        )
        # E11: Qwen respeta el boceto pero lo deja como render; Z-Image lo vuelve foto.
        crudo = await self.comfy.correr(
            "foto_img2img",
            {
                "prompt": prompt("fotografiar_personaje", desc),
                "semilla": semilla,
                "cambio": cambio,
            },
            {"imagen": qwen},
            piezas / "personaje_crudo.png",
        )
        mascara = await self.comfy.correr(
            "recortar", {}, {"imagen": crudo}, self.carpeta / "piezas" / "personaje_mascara.png"
        )
        destino = self.carpeta / "piezas" / "personaje.png"
        im_.con_alfa(Image.open(crudo), Image.open(mascara)).save(destino)
        thumb.parts["personaje"] = Part(
            file=str(destino.relative_to(self.carpeta)),
            input_hash=h,
            seconds=round(time.monotonic() - t0, 1),
        )
        return destino

    async def armar(self, thumb: Thumbnail, historia: str = "") -> AsyncIterator[Etapa | Batch]:
        """Arma una tanda de 5. `historia`: de qué trata (Spec-960). Va avisando las etapas y al final entrega la tanda."""
        validar(thumb, self.carpeta)
        t0 = time.monotonic()
        txt = await self.textos(thumb)  # antes de la GPU: si la IA no atiende, falla ya
        yield Etapa(JobStage.ESCENA)
        escena = await self.escena(thumb, historia)
        async for e in self.esperar_gpu():
            yield e
        semilla_piezas = (
            int(_hash(thumb.story_id), 16) % 1_000_000
        )  # la misma mientras no cambie nada
        yield Etapa(JobStage.PERSONAJE)
        fig_path = await self.personaje(thumb, semilla_piezas, txt.personaje)
        yield Etapa(JobStage.ESCENARIO)
        delante = await self.lo_que_tapa(thumb, txt)

        n = (thumb.last_batch.n + 1) if thumb.last_batch else 1
        semilla = random.randint(1, 1_000_000)
        i = thumb.input
        tono = self.arte.tono_valido(i.tone, i.place_description)
        luz = self.arte.luces[self.arte.luz_valida(i.light)]
        amb = escena.ambiente
        pedido = textos_.pedido_de_foto(txt, luz.pedido, amb)
        carpeta_tanda = self.carpeta / f"tanda_{n}"
        carpeta_tanda.mkdir(parents=True, exist_ok=True)
        figura_png = carpeta_tanda / "figura.png"  # la segunda referencia: la figura ya hecha
        im_.sobre_gris(Image.open(fig_path).convert("RGBA")).save(figura_png)
        boceto_fig = Image.open(self.carpeta / i.character_sketch)
        boceto_lugar = Image.open(self.carpeta / i.scene_sketch)
        tam = (self.arte.lienzo.ancho, self.arte.lienzo.alto)
        batch = Batch(n=n, seed=semilla, color=i.color, tone=tono)
        opciones = list(self.arte.opciones(i.en_su_lugar))[: self.arte.de_su_dibujo]
        lugar_png = carpeta_tanda / "lugar.png"
        boceto_lugar.convert("RGB").resize(tam).save(lugar_png)
        libres = self.arte.libres
        # la mirada muy de cerca es la segunda toma de la escena
        tomas = dict(zip(self.arte.tomas, escena.tomas[-1:], strict=False))
        claves = [*opciones, *libres, *tomas]
        for k, clave in enumerate(claves, start=1):
            yield Etapa(JobStage.COMPONIENDO, k, len(claves))
            visible = None
            entradas = {"storyboard": figura_png, "figura": lugar_png}
            pedido_foto = pedido
            if clave in tomas:
                pedido_foto = textos_.pedido_de_toma(txt, luz.pedido, amb, tomas[clave].pedido)
            else:
                base = opciones[0] if clave in libres else clave
                plantilla = None if i.en_su_lugar else self.arte.plantillas[base]
                sb, visible = bocetos.storyboard(
                    boceto_fig, boceto_lugar, delante, plantilla, self.arte
                )
                fig_ref = figura_png
                if clave in libres:
                    libre, visible = libres[clave], None
                    pedido_foto = textos_.pedido_de_libre(
                        txt, luz.pedido, luz.fondo, amb, libre.encuadre
                    )
                    if libre.como == "cerca":
                        cabeza = Image.open(carpeta_tanda / f"{base}_cabeza.png")
                        sb = bocetos.acercar(sb, cabeza, libre.parte)
                    else:
                        sb = ImageOps.mirror(sb)
                        fig_ref = carpeta_tanda / "figura_espejo.png"
                        ImageOps.mirror(Image.open(figura_png)).save(fig_ref)
                sb_png = carpeta_tanda / f"{clave}_bocetos.png"
                sb.save(sb_png)
                entradas = {"storyboard": sb_png, "figura": fig_ref}
            foto = await self._foto(pedido_foto, semilla + k, entradas, carpeta_tanda, clave)
            Image.open(foto).convert("RGB").resize(tam).save(
                carpeta_tanda / f"{clave}_sin_color.png"
            )
            if visible is None:  # dónde quedó la figura, para el texto y la luz
                m = await self.comfy.correr(
                    "recortar", {}, {"imagen": foto}, carpeta_tanda / f"{clave}_mascara.png"
                )
                visible = Image.open(m).convert("L").resize(tam)
            visible.save(carpeta_tanda / f"{clave}_alfa.png")
            jpg = carpeta_tanda / f"{clave}.jpg"
            _colorear(carpeta_tanda, clave, i, tono, self.arte).save(
                jpg, quality=self.arte.lienzo.calidad_jpg
            )
            batch.luz[clave] = im_.medir_luz(Image.open(jpg))
            batch.images.append(
                ThumbnailImage(
                    template=clave,
                    file=str(jpg.relative_to(self.carpeta)),
                    nombre=tomas[clave].nombre if clave in tomas else "",
                )
            )
        await self.comfy.liberar()
        batch.seconds = round(time.monotonic() - t0, 1)
        yield batch

    async def _foto(
        self, pedido: str, semilla: int, entradas: dict[str, Path], tanda: Path, clave: str
    ) -> Path:
        """Una foto de Klein con una sola criatura (Spec-960 D12): si aparece una cabeza de más, se
        repite con otra semilla; si ninguna sale bien, queda la que tenga menos."""
        c = self.arte.cabezas
        foto, cabeza = tanda / f"{clave}_foto.png", tanda / f"{clave}_cabeza.png"
        prueba, su_cabeza = tanda / f"{clave}_prueba.png", tanda / f"{clave}_prueba_cabeza.png"
        menos = None
        for v in range(c.intentos):
            await self.comfy.correr(
                "klein_bocetos",
                {"prompt": pedido, "semilla": semilla + v * 1000},
                entradas,
                prueba,
            )
            await self.comfy.correr(
                "sam3_texto", {"texto": c.texto, "umbral": c.umbral}, {"boceto": prueba}, su_cabeza
            )
            hay = im_.manchas(Image.open(su_cabeza), c.minimo)
            if menos is None or hay < menos:
                menos = hay
                prueba.replace(foto)
                su_cabeza.replace(cabeza)
            if hay <= 1:
                break
        for sobra in (prueba, su_cabeza):
            sobra.unlink(missing_ok=True)
        return foto

    # ── para editar (Spec-960 D11) ───────────────────────────────────────────────
    async def aclarar(self, thumb: Thumbnail, clave: str) -> AsyncIterator[Etapa]:
        """La misma foto, iluminada pareja por el modelo, y la terminada con una parte encima."""
        batch = thumb.last_batch
        sin_color = self.carpeta / f"tanda_{batch.n}" / f"{clave}_sin_color.png" if batch else None
        if sin_color is None or not sin_color.exists():
            raise ValueError(message("miniatura.falta_la_foto"))
        async for e in self.esperar_gpu():
            yield e
        yield Etapa(JobStage.ACLARANDO)
        await self.comfy.correr(
            "klein_bocetos",
            {"prompt": texto("foto_clara"), "semilla": batch.seed},
            {"storyboard": sin_color, "figura": sin_color},
            sin_color.with_name(f"{clave}_luz.png"),
        )
        await self.comfy.liberar()
        _mas_clara(sin_color.with_name(f"{clave}.jpg"), batch.color, self.arte)


def _mas_clara(jpg: Path, color: str, arte: Arte) -> None:
    """`<opción>_clara.jpg` desde la terminada y la iluminada, si ya se pidió (sin GPU)."""
    luz = jpg.with_name(f"{jpg.stem}_luz.png")
    if luz.exists():
        im_.aclarar(Image.open(jpg), Image.open(luz), color, arte).save(
            jpg.with_name(f"{jpg.stem}_clara.jpg"), quality=arte.lienzo.calidad_jpg
        )


def _colorear(tanda: Path, clave: str, i: ThumbnailInput, tono: str, arte: Arte) -> Image.Image:
    """El color de una opción desde lo guardado (la foto sin color y la figura visible), sin GPU."""
    sin_color = Image.open(tanda / f"{clave}_sin_color.png").convert("RGB")
    alfa = Image.open(tanda / f"{clave}_alfa.png").convert("L")
    return im_.colorear(sin_color, alfa, i.color, tono, arte)


def recolorear(thumb: Thumbnail, carpeta: Path, arte: Arte | None = None) -> Batch | None:
    """Cambia el color o el tono de la última tanda sin GPU (~1 s por imagen)."""
    a = arte or cargar_arte()
    batch = thumb.last_batch
    if batch is None:
        return None
    i = thumb.input
    tono = a.tono_valido(i.tone, i.place_description)
    for img in batch.images:
        base = carpeta / Path(img.file).with_suffix("")
        sin_color = base.parent / f"{base.name}_sin_color.png"
        alfa = base.parent / f"{base.name}_alfa.png"
        if not sin_color.exists() or not alfa.exists():
            continue
        _colorear(base.parent, base.name, i, tono, a).save(
            carpeta / img.file, quality=a.lienzo.calidad_jpg
        )
        _mas_clara(carpeta / img.file, i.color, a)
    batch.color, batch.tone = i.color, tono
    titulo.redibujar(thumb, carpeta, a)  # Spec-850: el texto vuelve encima
    return batch
