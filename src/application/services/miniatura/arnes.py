"""El arnés de las miniaturas (Spec-790 D15, §10.7): Python ordena, ComfyUI hace una cosa por vez.

  textos      la IA separa lo que escribió Yael: personaje solo, lugar vacío y relación (T3.3)
  personaje   boceto → `boceto_a_imagen` (prompts/personaje.md) → `recortar` → PNG con alfa
  escenario   boceto → `boceto_a_imagen` (prompts/escenario.md) → curva en Python →
              `foto_controlnet` con el boceto de guía (prompts/fotografiar_escenario.md, T6.6)
              → `recortar` (lo importante)
  fotos       Spec-820 S2: la IA escribe el prompt de la foto de cada plantilla mirando los
              bocetos y las referencias de luz (`referencias/`); sin IA, el fijo
  4 opciones  Spec-820, por plantilla: ubicar → espejar si tapa lo importante → la composición
              con la luz de Yael (niebla clara, figura en silueta, halo, ojos; el tronco delante
              si está escondida) → guía de profundidad → `foto_controlnet` (una sola foto) →
              controlar la luz (siempre de noche) → `recortar` la figura → despegar y mate → la
              niebla (Spec-860) → color → JPG
  la casilla  Spec-840, «Lo dibujé en el lugar donde va»: las 4 opciones son las composiciones
              de `arte.yaml`. Las fieles: la figura donde la dibujó (cortada con la silueta de
              su boceto), sin espejo, y la guía de la foto son sus dos bocetos juntos. Las
              «Parecida»: `reimaginar_escena` (Qwen con el escenario y el personaje) arma otra
              escena, que sigue el mismo camino (foto del personaje, prompt de la IA mirando la
              escena, guía con sus líneas). Las luces cálidas, solo dentro de la figura.

El personaje y el escenario se reusan mientras no cambien su boceto ni su descripción (hash).
La composición sin color y el alfa de cada opción quedan guardados: cambiar el color o el tono
no vuelve a usar la GPU (`recolorear`).
"""

from __future__ import annotations

import asyncio
import hashlib
import random
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura import textos as textos_
from src.application.services.miniatura import titulo
from src.application.services.miniatura.arte import CONFIG, Arte, prompt, texto
from src.application.services.miniatura.arte import arte as cargar_arte
from src.config import settings
from src.domain.interfaces import LLMProvider
from src.domain.jobs import JobStage
from src.domain.thumbnail import (
    Batch,
    ImageTexts,
    Part,
    Thumbnail,
    ThumbnailImage,
    ThumbnailInput,
)
from src.infrastructure.adapters.comfy.client import ComfyError, ComfyPort
from src.messages import message

REFERENCIAS = CONFIG / "referencias"  # Spec-820 S2: miniaturas de Yael, solo para la luz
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

    # ── los textos (T3.3) ────────────────────────────────────────────────────────
    async def textos(self, thumb: Thumbnail) -> ImageTexts:
        """Lo que la IA separó de las descripciones; se reusa mientras no cambien. Sin IA (los
        spikes) van las descripciones tal cual."""
        i = thumb.input
        # T6.5: la IA mira los bocetos, así que cambiar uno vuelve a leer.
        bocetos = [self.carpeta / i.character_sketch, self.carpeta / i.scene_sketch]
        h = _hash(
            i.figure_description,
            i.place_description,
            i.figure_action,
            *(b.read_bytes() for b in bocetos),
            texto("ia_sistema"),
            "textos-v4",
            *((texto("ia_ubicar"), texto("ia_medido")) if i.en_su_lugar else ()),
        )
        if thumb.texts and thumb.texts.input_hash == h:
            return thumb.texts
        if self.llm is None:
            return ImageTexts(
                personaje=i.figure_description,
                escenario=i.place_description,
                accion=i.figure_action,
                input_hash=h,
            )
        # D18: con la casilla, el lugar es el de su boceto: se mide dónde dibujó cada cosa
        medido, ventana = "", []
        if i.en_su_lugar:
            medido, ventana = await textos_.ubicar(self.llm, i, bocetos[1], self.arte)
        thumb.texts = await textos_.separar(self.llm, i, h, bocetos, medido, ventana)
        return thumb.texts

    # ── los prompts de la foto (Spec-820 S2) ─────────────────────────────────────
    async def fotos(self, thumb: Thumbnail, txt: ImageTexts) -> dict[str, str]:
        """Uno por plantilla; se reusan mientras no cambien los textos, la guía ni las
        referencias. Sin IA, el fijo."""
        i = thumb.input
        bocetos = [self.carpeta / i.character_sketch, self.carpeta / i.scene_sketch]
        refs = textos_.referencias(REFERENCIAS)
        opciones = list(self.arte.opciones(i.en_su_lugar))
        # Spec-840: con la casilla, la IA escribe las tomas fieles y los pedidos de «Parecida»
        fieles = [k for k in opciones if not self._reimaginar(k)] if i.en_su_lugar else None
        reimaginar = (
            {
                c.reimaginar: c.variacion
                for k in opciones
                if (c := self._reimaginar(k)) is not None and c.reimaginar
            }
            if i.en_su_lugar
            else {}
        )
        h = _hash(
            txt.input_hash,
            textos_.sistema_de_fotos(i.en_su_lugar),
            texto("ia_foto_pedido"),
            texto("una_foto"),
            texto("reimaginar"),
            *opciones,
            *(r.read_bytes() for r in refs),
            "fotos-v2",
        )
        if txt.fotos and txt.fotos_hash == h:
            return txt.fotos
        if self.llm is None:
            escondida = txt.a_medio_ver == "mucho"
            txt.fotos = {
                k: textos_.foto_fija(txt, escondida and k in self.arte.fundido.detras_en)
                for k in (fieles if fieles is not None else opciones)
            }
            txt.fotos |= {
                f"reimaginar_{v}": textos_.reimaginar_fijo(txt, var)
                for v, var in reimaginar.items()
            }
        else:
            txt.fotos = await textos_.prompts_de_foto(
                self.llm,
                i,
                txt,
                bocetos,
                refs,
                self.arte,
                claves=fieles,
                reimaginar=reimaginar,
                medir=True,
            )
        txt.fotos_hash = h
        return txt.fotos

    def _reimaginar(self, clave: str):
        """La composición «Parecida» de una clave (o None si no lo es)."""
        c = self.arte.composiciones.get(clave)
        return c if c is not None and c.reimaginar else None

    async def prompt_de_parecida(
        self, thumb: Thumbnail, txt: ImageTexts, escena: Path
    ) -> tuple[str, list[int]]:
        """S2d: la foto de una «Parecida» la escribe la IA mirando el boceto del personaje y la
        escena que armó Qwen (como si fuera el boceto del lugar). Sin IA, el fijo. En un interior, además, dónde quedó la
        ventana (Spec-860)."""
        if self.llm is None:
            return textos_.foto_fija(txt, False), []
        i = thumb.input
        r = await textos_.prompts_de_foto(
            self.llm,
            i,
            txt,
            [self.carpeta / i.character_sketch, escena],
            textos_.referencias(REFERENCIAS),
            self.arte,
            claves=["fiel"],
        )
        ventana: list[int] = []
        if txt.interior:
            _, ventana = await textos_.ubicar(self.llm, i, escena, self.arte)
        if self.liberar_llm is not None:  # la foto de la «Parecida» va en seguida en ComfyUI
            await self.liberar_llm()
        return r["fiel"], ventana

    # ── la GPU por turnos (D10) ──────────────────────────────────────────────────
    async def esperar_gpu(self) -> AsyncIterator[Etapa]:
        if self.liberar_llm is not None:
            await self.liberar_llm()
        await self.comfy.liberar()
        inicio = time.monotonic()
        avisado = False
        while await self.comfy.vram_libre_mb() < VRAM_NECESARIA_MB:
            if not avisado:
                avisado = True
                yield Etapa(JobStage.ESPERANDO_GPU)
            if time.monotonic() - inicio > ESPERA_GPU_S:
                raise ComfyError(message("miniatura.gpu_ocupada"))
            await asyncio.sleep(CADA_S)
            await self.comfy.liberar()  # ComfyUI descarga sus modelos recién cuando queda libre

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

    async def escenario(self, thumb: Thumbnail, semilla: int, desc: str) -> tuple[Path, Path]:
        i = thumb.input
        boceto = self.carpeta / i.scene_sketch
        h = _hash(
            boceto.read_bytes(),
            prompt("escenario", desc),
            prompt("fotografiar_escenario", desc),
            f"escenario-v2-{self.arte.escenario.cambio_foto}-{self.arte.escenario.guia}",
        )
        previo, imp = thumb.parts.get("escenario"), thumb.parts.get("importante")
        if (
            previo
            and imp
            and previo.input_hash == h
            and (self.carpeta / previo.file).exists()
            and (self.carpeta / imp.file).exists()
        ):
            return self.carpeta / previo.file, self.carpeta / imp.file
        t0 = time.monotonic()
        piezas = self.carpeta / "piezas"
        qwen = await self.comfy.correr(
            "boceto_a_imagen",
            {"prompt": prompt("escenario", desc), "semilla": semilla},
            {"boceto": boceto},
            piezas / "escenario_crudo.png",
        )
        oscuro = piezas / "escenario_oscurecido.png"
        im_.oscurecer_escenario(Image.open(qwen), self.arte).save(oscuro)
        guia = piezas / "escenario_guia.png"
        im_.scribble(Image.open(boceto)).save(guia)
        foto = await self.comfy.correr(
            "foto_controlnet",
            {
                "prompt": prompt("fotografiar_escenario", desc),
                "semilla": semilla,
                "cambio": self.arte.escenario.cambio_foto,
                "fuerza": self.arte.escenario.guia,
            },
            {"imagen": oscuro, "guia": guia},
            piezas / "escenario.png",
        )
        en_lienzo = piezas / "escenario_lienzo.png"
        im_.lienzo(Image.open(foto), self.arte).save(en_lienzo)
        importante = await self.comfy.correr(
            "recortar", {}, {"imagen": en_lienzo}, piezas / "importante.png"
        )
        thumb.parts["escenario"] = Part(
            file=str(foto.relative_to(self.carpeta)),
            input_hash=h,
            seconds=round(time.monotonic() - t0, 1),
        )
        thumb.parts["importante"] = Part(
            file=str(importante.relative_to(self.carpeta)), input_hash=h
        )
        return foto, importante

    # ── Spec-840: la composición de Yael ─────────────────────────────────────────
    async def _componer_en_su_lugar(
        self,
        thumb: Thumbnail,
        txt: ImageTexts,
        fotos: dict[str, str],
        clave: str,
        figura: Image.Image,
        esc_path: Path,
        carpeta_tanda: Path,
        semilla: int,
        halloween: bool,
    ) -> tuple[Image.Image, Image.Image, str, Image.Image, list[int]]:
        """→ (composición con la luz, guía de la foto, prompt de la foto, dónde va la figura, la
        caja de la ventana).

        Fiel (D1): la figura donde la dibujó, cortada con la silueta de su boceto, sobre el
        escenario sin espejo; la guía son sus dos bocetos juntos.
        «Parecida» (D2, S2d): Qwen reimagina la escena con el escenario y el personaje ya hechos;
        esa escena se usa como un boceto nuevo y sigue el mismo camino que las fieles: la
        criatura pasa por la foto del personaje, la IA escribe la foto mirando la escena y la
        guía son sus líneas grandes."""
        i = thumb.input
        a = self.arte
        boceto_fig = Image.open(self.carpeta / i.character_sketch)
        clara = im_.es_clara(figura, a)
        c = self._reimaginar(clave)
        if c is None:
            f, alfa = im_.en_su_lugar(figura, boceto_fig, a)
            fondo = im_.lienzo(Image.open(esc_path), a)  # sin espejo: el lugar es el de ella
            comp = im_.componer_con_luz(fondo, f, (0, 0), alfa, a, clara)
            guia = im_.guia_bocetos(boceto_fig, Image.open(self.carpeta / i.scene_sketch), a)
            return comp, guia, fotos[clave], alfa, txt.ventana
        ref = carpeta_tanda / "personaje_ref.png"
        if not ref.exists():
            im_.sobre_gris(figura).save(ref)
        figuras = max(1, im_.contar_figuras(figura.getchannel("A")))
        for intento in range(2):  # Spec-860: a veces dibuja dos criaturas; se rehace una vez
            qwen = await self.comfy.correr(
                "reimaginar_escena",
                {
                    "prompt": textos_.de_noche(
                        fotos[f"reimaginar_{c.reimaginar}"], txt.interior, halloween
                    ),
                    "semilla": semilla + 1000 * intento,
                },
                {"escenario": esc_path, "personaje": ref},
                carpeta_tanda / f"{clave}_qwen.png",
            )
            escena = im_.lienzo(Image.open(qwen), a)
            escena_png = carpeta_tanda / f"{clave}_escena.png"
            escena.save(escena_png)
            m0 = await self.comfy.correr(
                "recortar", {}, {"imagen": escena_png}, carpeta_tanda / f"{clave}_escena_m.png"
            )
            if im_.contar_figuras(Image.open(m0)) <= figuras:
                break
        # la criatura «fotografiada», como la pieza del personaje (E11: si no, se ve render)
        sola = Image.composite(
            escena,
            Image.new("RGB", escena.size, (128, 128, 128)),
            Image.open(m0).convert("L").resize(escena.size),
        )
        sola_png = carpeta_tanda / f"{clave}_criatura_qwen.png"
        sola.save(sola_png)
        cruda = await self.comfy.correr(
            "foto_img2img",
            {
                "prompt": prompt("fotografiar_personaje", txt.personaje),
                "semilla": semilla,
                "cambio": a.personaje.cambio_foto,
            },
            {"imagen": sola_png},
            carpeta_tanda / f"{clave}_criatura_cruda.png",
        )
        mc = await self.comfy.correr(
            "recortar", {}, {"imagen": cruda}, carpeta_tanda / f"{clave}_criatura_m.png"
        )
        pieza = im_.lienzo_rgba(im_.con_alfa(Image.open(cruda), Image.open(mc)), a)
        alfa = pieza.getchannel("A")
        prompt_foto, ventana = await self.prompt_de_parecida(thumb, txt, escena_png)
        comp = im_.componer_con_luz(escena, pieza, (0, 0), alfa, a, clara)
        return comp, im_.lineas_de_escena(escena, alfa), prompt_foto, alfa, ventana

    # ── la tanda ─────────────────────────────────────────────────────────────────
    async def armar(self, thumb: Thumbnail) -> AsyncIterator[Etapa | Batch]:
        """Arma una tanda de 4. Va avisando las etapas y al final entrega la tanda."""
        validar(thumb, self.carpeta)
        t0 = time.monotonic()
        txt = await self.textos(thumb)  # antes de la GPU: si la IA no atiende, falla ya
        fotos = await self.fotos(thumb, txt)
        async for e in self.esperar_gpu():
            yield e
        semilla_piezas = (
            int(_hash(thumb.story_id), 16) % 1_000_000
        )  # la misma mientras no cambie nada
        yield Etapa(JobStage.PERSONAJE)
        fig_path = await self.personaje(thumb, semilla_piezas, txt.personaje)
        yield Etapa(JobStage.ESCENARIO)
        esc_path, imp_path = await self.escenario(thumb, semilla_piezas, txt.escenario)

        n = (thumb.last_batch.n + 1) if thumb.last_batch else 1
        semilla = random.randint(1, 1_000_000)
        i = thumb.input
        tono = self.arte.tono_valido(i.tone, i.place_description)
        carpeta_tanda = self.carpeta / f"tanda_{n}"
        carpeta_tanda.mkdir(parents=True, exist_ok=True)
        figura = Image.open(fig_path).convert("RGBA")
        apoyo = im_.apoyo(figura)
        clara = im_.es_clara(figura, self.arte)
        halloween = self.arte.tonos[tono].figura
        escenario = Image.open(esc_path)
        importante = Image.open(imp_path)
        batch = Batch(n=n, seed=semilla, color=i.color, tone=tono)
        opciones = list(self.arte.opciones(i.en_su_lugar))
        total = len(opciones)
        # T6.7 → Spec-820: escondida (detrás de un árbol, asomándose): en `detras_en` Python pone
        # un tronco delante y la guía lo marca como lo más cercano. Spec-840: con la casilla no
        # (lo que tapa a la figura ya está en sus bocetos).
        escondida = txt.a_medio_ver == "mucho" and not i.en_su_lugar
        for k, clave in enumerate(opciones, start=1):
            yield Etapa(JobStage.COMPONIENDO, k, total)
            comp_png, guia_png = (
                carpeta_tanda / f"{clave}_comp.png",
                carpeta_tanda / f"{clave}_guia.png",
            )
            if i.en_su_lugar:
                comp, guia, prompt_foto, alfa, ventana = await self._componer_en_su_lugar(
                    thumb,
                    txt,
                    fotos,
                    clave,
                    figura,
                    esc_path,
                    carpeta_tanda,
                    semilla + k,
                    halloween,
                )
                comp.save(comp_png)
                guia.save(guia_png)
                respeta = self.arte.composiciones[clave].modo == "respeta"
            else:
                p = self.arte.plantillas[clave]
                detras = escondida and clave in self.arte.fundido.detras_en
                f, pos = im_.ubicar(im_.figura_recortada(figura, p.recorte), p, apoyo, self.arte)
                alfa = im_.alfa_en_cuadro(f, pos, self.arte)
                espejo = im_.espejo_conviene(alfa, importante)
                fondo = im_.lienzo(escenario, self.arte, espejo)
                comp = im_.componer_con_luz(fondo, f, pos, alfa, self.arte, clara)
                tronco = im_.mascara_tronco(alfa, self.arte) if detras else None
                if tronco is not None:
                    comp = im_.pegar_tronco(comp, tronco, semilla + k, self.arte)
                comp.save(comp_png)
                im_.profundidad(comp, alfa, self.arte, tronco).save(guia_png)
                prompt_foto = fotos[clave]
                ventana = []  # la plantilla reubica: la niebla, al ras del piso
                respeta = p.modo == "respeta"
            cambio, fuerza = self.arte.foto(clave)
            # Tanda 18: a veces la foto inventa una cabeza de más (dos pares de ojos). Se nota
            # sin IA y se rehace una vez con otra semilla; si insiste, queda la segunda.
            for intento in range(2):
                foto = await self.comfy.correr(
                    "foto_controlnet",
                    {
                        "prompt": textos_.de_noche(prompt_foto, txt.interior, halloween),
                        "semilla": semilla + k + 1000 * intento,
                        "cambio": cambio,
                        "fuerza": fuerza,
                    },
                    {"imagen": comp_png, "guia": guia_png},
                    carpeta_tanda / f"{clave}_foto.png",
                )
                cruda = Image.open(foto)
                de_dia = im_.brillo(cruda) > self.arte.luz.noche.de_dia  # Spec-860
                otra_cabeza = im_.contar_ojos(cruda) >= 4  # dos pares de ojos
                if not de_dia and not otra_cabeza:
                    break
            control = im_.controlar_luz(Image.open(foto).convert("RGB"), self.arte)
            control_png = carpeta_tanda / f"{clave}_control.png"
            control.save(control_png)
            # la figura donde quedó en la foto (la foto la mueve un poco al reinterpretar)
            mascara = await self.comfy.correr(
                "recortar", {}, {"imagen": control_png}, carpeta_tanda / f"{clave}_figura.png"
            )
            figura_foto = Image.open(mascara).convert("L").resize(control.size)
            if i.en_su_lugar:  # D17: a veces recorta otra cosa (la lámpara)
                figura_foto = im_.figura_o_composicion(figura_foto, alfa, self.arte)
            final = im_.despegar(control, figura_foto, self.arte)
            if not clara:
                final = im_.mate(final, figura_foto, self.arte)
            if respeta:  # al reinterpretar la figura se mueve (tanda 17)
                rojos = i.en_su_lugar and textos_.retoques(i, self.arte)[0]
                color_ojos = self.arte.retoque.ojos_rojos.color if rojos else None
                final = im_.devolver_ojos(final, comp, figura_foto, self.arte, color_ojos)
            if i.en_su_lugar:  # Spec-840: la lámpara y lo que inventa la foto no quedan naranjas
                final = im_.sin_calidos_afuera(final, figura_foto)
            ventana = im_.ajustar_ventana(control, ventana, self.arte)
            final = im_.poner_niebla(  # Spec-860: al final, para que el color la tome
                final, figura_foto, semilla + k, self.arte, txt.interior, ventana
            )
            final.save(carpeta_tanda / f"{clave}_sin_color.png")
            figura_foto.save(carpeta_tanda / f"{clave}_alfa.png")
            jpg = carpeta_tanda / f"{clave}.jpg"
            _colorear(carpeta_tanda, clave, i, tono, self.arte).save(
                jpg, quality=self.arte.lienzo.calidad_jpg
            )
            batch.luz[clave] = im_.medir_luz(Image.open(jpg))
            batch.images.append(
                ThumbnailImage(template=clave, file=str(jpg.relative_to(self.carpeta)))
            )
        await self.comfy.liberar()
        batch.seconds = round(time.monotonic() - t0, 1)
        yield batch


def _colorear(tanda: Path, clave: str, i: ThumbnailInput, tono: str, arte: Arte) -> Image.Image:
    """El color de una opción desde lo guardado, sin GPU. Las de la casilla llevan además los ojos y
    las manchas (Spec-840 D14, D15)."""
    sin_color = Image.open(tanda / f"{clave}_sin_color.png").convert("RGB")
    alfa = Image.open(tanda / f"{clave}_alfa.png").convert("L")
    foto, comp = tanda / f"{clave}_foto.png", tanda / f"{clave}_comp.png"
    if clave not in arte.composiciones or not foto.exists() or not comp.exists():
        return im_.colorear(sin_color, alfa, i.color, tono, arte)
    rojos, limpiar = textos_.retoques(i, arte)
    return im_.colorear_en_su_lugar(
        sin_color, alfa, Image.open(foto), Image.open(comp), i.color, tono, rojos, limpiar, arte
    )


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
    batch.color, batch.tone = i.color, tono
    titulo.redibujar(thumb, carpeta, a)  # Spec-850: el texto vuelve encima
    return batch
