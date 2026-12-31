"""El arnés de las miniaturas (Spec-790 D15, Spec-970): Python ordena, ComfyUI hace una cosa por vez.

  figura      la IA escribe cómo es (`textos.describir`) → boceto → `boceto_a_imagen`
              (prompts/personaje.md) → `foto_img2img` → `recortar` → PNG con alfa
  la escena   la IA lee todo junto (también la historia): qué entendió, la ficha y los avisos; lo que
              ella corrigió manda
  el mockup   `sam3_texto` recorta de los dibujos lo que nombra la ficha y Python arma la escena en
              dos encuadres (`mockup.py`): su figura o, si hace falta otra pose, el muñeco
  4 fotos     dos por encuadre (o las cuatro del que eligió): `qwen_mockup` (el mockup y lo que se ve
              de su figura) → el control cuenta cabezas y manos y repite si no coincide → color → JPG

La figura, la escena y el mockup se reusan mientras no cambie lo que leen (hash). La foto sin color y
dónde va la luz de cada opción quedan guardadas: cambiar el color o el tono no vuelve a usar la GPU
(`recolorear`).
"""

from __future__ import annotations

import asyncio
import hashlib
import random
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from src.application.services.gpu import esperar_gpu
from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura import mockup as mockup_
from src.application.services.miniatura import textos as textos_
from src.application.services.miniatura import titulo
from src.application.services.miniatura.arte import Arte, prompt, texto
from src.application.services.miniatura.arte import arte as cargar_arte
from src.config import settings
from src.domain.interfaces import LLMProvider
from src.domain.jobs import JobStage
from src.domain.thumbnail import (
    Aviso,
    Batch,
    Ficha,
    ImageTexts,
    MockupData,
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

    # ── cómo es la figura (T3.3) ─────────────────────────────────────────────────
    async def textos(self, thumb: Thumbnail) -> ImageTexts:
        """Cómo es la figura, escrito por la IA; se reusa mientras no cambien «Cómo es» ni su
        boceto. Sin IA (los spikes) va su descripción tal cual."""
        i = thumb.input
        boceto = self.carpeta / i.character_sketch
        h = _hash(i.figure_description, boceto.read_bytes(), texto("ia_personaje"), "textos-970c")
        if thumb.texts and thumb.texts.input_hash == h:
            return thumb.texts
        if self.llm is None:
            thumb.texts = ImageTexts(personaje=i.figure_description, input_hash=h)
        else:
            thumb.texts = await textos_.describir(self.llm, i, h, boceto)
        return thumb.texts

    # ── la escena (Spec-960 D8, Spec-970 D1) ─────────────────────────────────────
    async def escena(self, thumb: Thumbnail, historia: str) -> Scene:
        """Qué escena quiso contar, leyendo todo junto, con la ficha y los avisos; se reusa mientras
        no cambie nada de eso. Lo que ella corrigió (`scene_text`) va en el pedido y manda."""
        i = thumb.input
        if self.llm is None:
            thumb.scene = thumb.scene or Scene(accion=i.figure_action, lugar=i.place_description)
            return thumb.scene
        bocetos = [self.carpeta / i.character_sketch, self.carpeta / i.scene_sketch]
        luz = self.arte.luces[self.arte.luz_valida(i.light)]
        como_es_la_luz = f"{luz.nombre}. {luz.ayuda}."
        pedido = textos_.pedido_de_escena(i, como_es_la_luz, historia)
        h = _hash(pedido, texto("ia_escena"), *(b.read_bytes() for b in bocetos), "escena-970")
        if thumb.scene is None or thumb.scene.input_hash != h:
            thumb.scene = await textos_.leer_escena(
                self.llm, i, como_es_la_luz, historia, h, bocetos
            )
        return thumb.scene

    # ── el mockup (Spec-970 D4, D7) ──────────────────────────────────────────────
    async def mockup(self, thumb: Thumbnail, escena: Scene) -> MockupData:
        """Los dos encuadres, desde su figura terminada, su boceto del lugar y la ficha. Se reusan
        mientras no cambie nada de eso."""
        i, f, c = thumb.input, escena.ficha, self.arte.mockup
        lugar_png = self.carpeta / i.scene_sketch
        pose = i.pose if f.como == "detras" else ""
        h = _hash(
            thumb.parts["personaje"].input_hash,
            lugar_png.read_bytes(),
            f.model_dump_json(),
            c.model_dump_json(),
            *(p.model_dump_json() for p in self.arte.poses.values()),
            f"mockup-970d-{i.en_su_lugar}-{pose}-{self._luz_de_tela(i, f)}",
        )
        carpeta = self.carpeta / "mockup"
        listos = [carpeta / f"{n}{x}.png" for n in (1, 2) for x in ("", "_criatura", "_luz")]
        if thumb.mockup and thumb.mockup.input_hash == h and all(x.exists() for x in listos):
            thumb.mockup.firma = i.firma()
            return thumb.mockup
        carpeta.mkdir(parents=True, exist_ok=True)
        tam = (self.arte.lienzo.ancho, self.arte.lienzo.alto)
        fig = Image.open(self.carpeta / thumb.parts["personaje"].file).convert("RGBA").resize(tam)
        lugar = Image.open(lugar_png).convert("RGB").resize(tam)
        fig_png, chico_png = carpeta / "figura.png", carpeta / "lugar.png"
        im_.sobre_gris(fig).save(fig_png)
        lugar.save(chico_png)
        m = await self._mascaras(f, fig_png, chico_png, i.en_su_lugar, carpeta)
        encuadres = await asyncio.to_thread(
            mockup_.armar, fig, lugar, f, m, i.en_su_lugar, self.arte, pose
        )
        for n, x in enumerate(encuadres, start=1):
            x.imagen.save(carpeta / f"{n}.png")
            x.criatura.save(carpeta / f"{n}_criatura.png")
            x.luz.save(carpeta / f"{n}_luz.png")
        uno = encuadres[0]
        claves = [uno.aviso, "luz_de_tela" if self._luz_de_tela(i, f) else ""]
        thumb.mockup = MockupData(
            camino=uno.camino,
            hay_muneco=f.como == "detras" and f.tapa_vertical and m.tapa is not None,
            avisos=[Aviso(tipo=k, texto=message(f"miniatura.aviso_{k}")) for k in claves if k],
            input_hash=h,
            firma=i.firma(),
        )
        return thumb.mockup

    async def _mascaras(
        self, f: Ficha, fig: Path, lugar: Path, en_su_lugar: bool, carpeta: Path
    ) -> mockup_.Mascaras:
        """Lo que nombra la ficha, recortado de los dibujos por SAM 3 (solo lo que hace falta)."""
        tam = (self.arte.lienzo.ancho, self.arte.lienzo.alto)

        async def una(de: Path, cosa: str) -> Image.Image | None:
            m = await self.comfy.correr(
                "sam3_texto",
                {"texto": cosa, "umbral": self.arte.mockup.umbral},
                {"boceto": de},
                carpeta / "mascara.png",
            )
            m = mockup_.binaria(Image.open(m), tam)
            return m if m.getbbox() else None

        async def la_primera(de: Path, *cosas: str) -> Image.Image | None:
            for cosa in dict.fromkeys(cosas):
                if (m := await una(de, cosa)) is not None:
                    return m
            return None

        m = mockup_.Mascaras()
        if f.como != "suelta":
            m.cabeza = await la_primera(fig, f"{f.cabeza[0]}:1", "head:1")
            if len(f.cabeza) > 1:  # las astas, las orejas: se ven con la cabeza
                m.lleva = await una(fig, f"{f.cabeza[1]}:2")
            m.manos = await la_primera(fig, f"{f.mano}:2", "hand:2")
        if f.como == "abertura":
            if f.brazo:
                m.brazos = await una(fig, f"{f.brazo}:2")
            if f.tapa and not en_su_lugar:
                m.tapa = await una(lugar, f"{f.tapa}:1")
        elif f.como == "detras":
            corto = re.split(r" (?:in|on|at|near|by|with) ", f.tapa)[0].split()[-1]  # «tree»
            m.tapa = await la_primera(lugar, f"{f.tapa}:1", f"{corto}:1")
        elif f.libre:
            m.libre = await una(lugar, f"{f.libre}:1")
        return m

    def _luz_de_tela(self, i: ThumbnailInput, f: Ficha) -> bool:
        """D10: hay que avisar que la luz va desde atrás, porque ella eligió otra."""
        return f.sombra and self.arte.luz_valida(i.light) != "atras"

    async def preparar(self, thumb: Thumbnail, historia: str) -> AsyncIterator[Etapa]:
        """Lo de antes de la foto: la escena, su figura terminada y el mockup."""
        yield Etapa(JobStage.ESCENA)
        txt = await self.textos(thumb)  # antes de la GPU: si la IA no atiende, falla ya
        escena = await self.escena(thumb, historia)
        async for e in self.esperar_gpu():
            yield e
        yield Etapa(JobStage.PERSONAJE)
        # la misma semilla mientras no cambie nada
        await self.personaje(thumb, int(_hash(thumb.story_id), 16) % 1_000_000, txt.personaje)
        yield Etapa(JobStage.ESCENARIO)
        await self.mockup(thumb, escena)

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
        """Arma una tanda de 4. `historia`: de qué trata (Spec-960). Va avisando las etapas y al
        final entrega la tanda."""
        validar(thumb, self.carpeta)
        t0 = time.monotonic()
        async for e in self.preparar(thumb, historia):
            yield e
        txt, escena, maqueta = thumb.texts, thumb.scene, thumb.mockup
        n = (thumb.last_batch.n + 1) if thumb.last_batch else 1
        semilla = random.randint(1, 1_000_000)
        i = thumb.input
        tono = self.arte.tono_valido(i.tone, i.place_description)
        luz = self.arte.luces[self.arte.luz_valida(i.light)].pedido
        if escena.ficha.sombra:  # D10
            luz = self.arte.luz_de_tela
        pedido = textos_.pedido_de_foto(txt, escena, luz, maqueta.camino)
        tanda = self.carpeta / f"tanda_{n}"
        tanda.mkdir(parents=True, exist_ok=True)
        tam = (self.arte.lienzo.ancho, self.arte.lienzo.alto)
        batch = Batch(n=n, seed=semilla, color=i.color, tone=tono)
        fotos = self.arte.a_armar(i.framing)
        esperado: dict[int, tuple[int, ...]] = {}  # cabezas, y las manos que valen
        for k, (clave, encuadre) in enumerate(fotos, start=1):
            yield Etapa(JobStage.COMPONIENDO, k, len(fotos))
            base = self.carpeta / "mockup"
            entradas = {
                "storyboard": base / f"{encuadre}.png",
                "criatura": base / f"{encuadre}_criatura.png",
            }
            if encuadre not in esperado:
                esperado[encuadre] = await self._que_se_espera(maqueta, entradas["criatura"], tanda)
                if encuadre != 1 and maqueta.camino != "muneco":
                    # de cerca, el borde corta alguna mano: valen también las del encuadre entero
                    entera = base / "1_criatura.png"
                    otras = esperado.get(1) or await self._que_se_espera(maqueta, entera, tanda)
                    esperado[encuadre] = (*esperado[encuadre], otras[1])
            foto, coincide = await self._foto(
                pedido, semilla + k, entradas, tanda, clave, esperado[encuadre]
            )
            Image.open(foto).convert("RGB").resize(tam, Image.Resampling.LANCZOS).save(
                tanda / f"{clave}_sin_color.png"
            )
            alfa = Image.open(base / f"{encuadre}_luz.png").convert("L")
            if maqueta.camino == "muneco":  # la criatura no tiene la silueta del muñeco
                alfa = await self._figura_de(foto, tanda / f"{clave}_figura.png", tam) or alfa
            alfa.save(tanda / f"{clave}_alfa.png")
            jpg = tanda / f"{clave}.jpg"
            _colorear(tanda, clave, i, tono, self.arte).save(
                jpg, quality=self.arte.lienzo.calidad_jpg
            )
            batch.luz[clave] = im_.medir_luz(Image.open(jpg))
            batch.images.append(
                ThumbnailImage(
                    template=clave, file=str(jpg.relative_to(self.carpeta)), revisar=not coincide
                )
            )
        await self.comfy.liberar()
        batch.seconds = round(time.monotonic() - t0, 1)
        yield batch

    # ── la foto y su control (Spec-970 D5, D6) ───────────────────────────────────
    async def _contar(self, imagen: Path, tanda: Path) -> tuple[int, int]:
        """Cuántas cabezas y cuántas manos se ven."""
        c = self.arte.control
        cuenta = []
        for nombre, umbral, minimo in (
            (c.cabezas, c.umbral_cabezas, c.minimo_cabezas),
            (c.manos, c.umbral_manos, c.minimo_manos),
        ):
            m = await self.comfy.correr(
                "sam3_texto",
                {"texto": nombre, "umbral": umbral},
                {"boceto": imagen},
                tanda / "cuenta.png",
            )
            cuenta.append(im_.manchas(Image.open(m), minimo))
        return cuenta[0], cuenta[1]

    async def _que_se_espera(
        self, maqueta: MockupData, criatura: Path, tanda: Path
    ) -> tuple[int, int]:
        """Las cabezas y las manos que tiene que haber: las que el mismo control ve en el mockup
        (así, unas manos que no reconoce no hacen repetir la foto). Con el muñeco, las de la
        pose."""
        if maqueta.camino == "muneco":
            return 1, self.arte.poses["asomado"].manos
        cabezas, manos = await self._contar(criatura, tanda)
        return max(cabezas, 1), manos

    async def _foto(
        self,
        pedido: str,
        semilla: int,
        entradas: dict[str, Path],
        tanda: Path,
        clave: str,
        esperado: tuple[int, ...],
    ) -> tuple[Path, bool]:
        """Una foto con las mismas cabezas y manos que el mockup. Si no coincide, otra semilla; si
        ninguna coincide, queda la más parecida (y se avisa)."""
        foto, prueba = tanda / f"{clave}_foto.png", tanda / f"{clave}_prueba.png"
        mejor = None
        for v in range(self.arte.control.intentos):
            await self.comfy.correr(
                "qwen_mockup", {"prompt": pedido, "semilla": semilla + v * 1000}, entradas, prueba
            )
            cabezas, manos = await self._contar(prueba, tanda)
            lejos = 2 * abs(cabezas - esperado[0]) + min(abs(manos - x) for x in esperado[1:])
            if mejor is None or lejos < mejor:
                mejor = lejos
                prueba.replace(foto)
            if lejos == 0:
                break
        prueba.unlink(missing_ok=True)
        return foto, mejor == 0

    async def _figura_de(
        self, foto: Path, destino: Path, tam: tuple[int, int]
    ) -> Image.Image | None:
        await self.comfy.correr(
            "sam3_texto",
            {"texto": "creature:1", "umbral": self.arte.mockup.umbral},
            {"boceto": foto},
            destino,
        )
        m = Image.open(destino).convert("L").resize(tam)
        return m if mockup_.binaria(m).getbbox() else None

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
