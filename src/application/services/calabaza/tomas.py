"""Las tomas habladas (Spec-830 C3): LTX una por llamada, con la guía de voz de su tramo y la pose
de la biblioteca. Cada toma se guarda por la huella de su tramo y su semilla, y se reusa.

- **«Armar las tomas»:** por tramo, hasta `intentos` semillas para tener `por_tramo` que no se
  corren ni se acercan (D18, `escala`). La boca no se mide: la juzga Lucas (D20).
- **«Otra toma»:** suma una (hasta `intentos` semillas para que sirva; si ninguna, la mejor con
  su nota). Nunca borra ni reemplaza otra (principio 6).
"""

import asyncio
import math
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageChops

from src.application.services.calabaza.audio import ff
from src.application.services.calabaza.config import (
    WORKFLOWS,
    Biblioteca,
    Config,
    prompt,
    prompt_banco,
)
from src.application.services.calabaza.estado import Estado, Toma, Tramo
from src.application.services.calabaza.plan import hojita_de
from src.infrastructure.adapters.muneco.client import MunecoPort


def cuadros_ltx(segundos: float, fps: int) -> int:
    """LTX pide 8k + 1 cuadros."""
    return 8 * math.ceil(segundos * fps / 8) + 1


def guia(estado: Estado, tramo: Tramo, carpeta: Path, cfg: Config) -> Path:
    """El tramo de voz que escucha LTX: de su oración, comprimido y fuerte (S1, S3)."""
    ruta = carpeta / "guias" / f"{tramo.clave}.wav"
    if not ruta.exists():
        ruta.parent.mkdir(parents=True, exist_ok=True)
        o = estado.oraciones[tramo.oracion]
        ff(
            "-ss", f"{tramo.desde_o:.3f}", "-t", f"{tramo.hasta_o - tramo.desde_o:.3f}",
            "-i", carpeta / o.archivo,
            "-af", f"apad,{cfg.tomas.guia_filtro}", "-t", f"{tramo.dura:.3f}",
            "-ac", 1, "-ar", cfg.tomas.guia_hz, "-sample_fmt", "s16", ruta,
        )  # fmt: skip
    return ruta


def _naranja(im: Image.Image) -> int:
    """Cuántos píxeles naranjas (la cabeza) hay: tono 8–32, saturado y no oscuro (810)."""
    h, s, v = im.convert("HSV").split()
    m = ImageChops.multiply(
        h.point(lambda x: 255 if 8 < x < 32 else 0), s.point(lambda x: 255 if x > 90 else 0)
    )
    m = ImageChops.multiply(m, v.point(lambda x: 255 if x > 50 else 0))
    return m.histogram()[255]


def escala(toma: Path, cabeza: tuple[float, float, float, float]) -> float:
    """Cuánto crece lo naranja alrededor de la cabeza del primer al último cuadro: > `zoom_max`
    es que la cámara se acercó o la Calabaza se corrió (S3 v2)."""
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "a.png", Path(tmp) / "b.png"
        ff("-i", toma, "-frames:v", 1, a)
        ff("-sseof", "-0.2", "-i", toma, "-update", 1, "-frames:v", 1, b)
        ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    w, h = ia.size
    x0, y0, x1, y1 = cabeza[0] * w, cabeza[1] * h, cabeza[2] * w, cabeza[3] * h
    cw, ch = x1 - x0, y1 - y0
    caja = (
        int(max(0, x0 - cw * 0.5)),
        int(max(0, y0 - ch * 0.3)),
        int(min(w, x1 + cw * 0.5)),
        int(min(h, y1 + ch * 0.6)),
    )
    return round(_naranja(ib.crop(caja)) / (_naranja(ia.crop(caja)) or 1), 2)


def _tapa(im: Image.Image, tono: tuple[int, int], sat: int, luz: int) -> Image.Image:
    h, s, v = im.convert("HSV").split()
    m = ImageChops.multiply(
        h.point(lambda x: 255 if tono[0] < x < tono[1] else 0),
        s.point(lambda x: 255 if x > sat else 0),
    )
    return ImageChops.multiply(m, v.point(lambda x: 255 if x > luz else 0))


def _de_punta_a_punta(perfil: bytes, corte: float) -> tuple[int, int]:
    """Dónde empieza y dónde termina lo que pasa de `corte` × el máximo."""
    minimo = max(perfil) * corte
    pasan = [i for i, v in enumerate(perfil) if v > minimo]
    return (pasan[0], pasan[-1] + 1) if pasan else (0, 0)


def _boca_violeta(im: Image.Image) -> float:
    """Cuánto brilla de violeta la boca, en milésimos de la cabeza.

    La cabeza se busca por su naranja fuerte: con uno más flojo entra el fondo con velas de los
    planos de lejos, y se terminaba midiendo la capa (Spec-920). Ese naranja llega hasta arriba
    de los dientes; de ahí para abajo está la boca."""
    w, h = im.size
    x = int(w * 0.3)
    naranja = _tapa(im, (8, 24), 170, 100).crop((x, 0, int(w * 0.745), int(h * 0.737)))
    x0, x1 = _de_punta_a_punta(
        naranja.resize((naranja.width, 1), Image.Resampling.BOX).tobytes(), 0.3
    )
    if x1 - x0 < 2:
        return 0.0
    cabeza = naranja.crop((x0, 0, x1, naranja.height))
    y0, y1 = _de_punta_a_punta(
        cabeza.resize((1, cabeza.height), Image.Resampling.BOX).tobytes(), 0.12
    )
    ancho, alto = x1 - x0, y1 - y0
    if alto < 2:
        return 0.0
    caja = (
        int(x + x0 + ancho * 0.15),
        int(y0 + alto * 0.86),
        int(x + x1 - ancho * 0.03),
        int(y0 + alto * 1.2),
    )
    return 1000 * _tapa(im, (165, 225), 100, 85).crop(caja).histogram()[255] / (ancho * alto)


def violeta(toma: Path) -> float:
    """El peor momento de la toma: a veces LTX le prende la boca por dentro, como los ojos
    (Spec-910). El promedio no sirve: con la boca cerrada a ratos, se diluye."""
    with tempfile.TemporaryDirectory() as tmp:
        ff("-i", toma, "-vf", "fps=8", Path(tmp) / "%03d.png")
        medidas = [
            _boca_violeta(Image.open(p).convert("RGB")) for p in sorted(Path(tmp).glob("*.png"))
        ]
    return round(max(medidas, default=0.0), 2)


def guia_del_muneco(tramo: Tramo, carpeta: Path) -> Path:
    return carpeta / "guias" / f"{tramo.clave}_muneco.mp4"


async def mover_muneco(
    muneco: MunecoPort, estado: Estado, tramo: Tramo, carpeta: Path, cfg: Config
) -> None:
    """La guía de profundidad del tramo, si todavía no está: la misma para todas sus semillas."""
    destino = guia_del_muneco(tramo, carpeta)
    if destino.exists():
        return
    o = estado.oraciones[tramo.oracion]
    with tempfile.TemporaryDirectory() as tmp:
        voz = Path(tmp) / "voz.wav"
        ff("-ss", f"{tramo.desde_o:.3f}", "-t", f"{tramo.hasta_o - tramo.desde_o:.3f}",
           "-i", carpeta / o.archivo, "-af", "apad", "-t", f"{tramo.dura:.3f}",
           "-ac", 1, "-sample_fmt", "s16", voz)  # fmt: skip
        await muneco.guia(hojita_de(tramo), voz, cuadros_ltx(tramo.dura, cfg.tomas.fps), destino)


def vista(
    estado: Estado, tramo: Tramo, toma: Path, carpeta: Path, cfg: Config, destino: Path
) -> None:
    """La toma con su tramo de voz (ya un poco antes, D7), para mirarla en la página."""
    ff(
        "-i", toma, "-ss", f"{tramo.desde + cfg.armado.voz_antes_s:.3f}", "-t", f"{tramo.dura:.3f}",
        "-i", carpeta / estado.voz, "-map", "0:v", "-map", "1:a",
        "-vf", "format=yuv420p", "-c:v", "libx264", "-crf", 22, "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "128k", "-t", f"{tramo.dura:.3f}", "-movflags", "+faststart", destino,
    )  # fmt: skip


def _semillas(estado: Estado, tramo: Tramo, cfg: Config) -> list[int]:
    usadas = {t.semilla for t in estado.de(tramo).tomas}
    lista = [s for s in cfg.tomas.semillas if s not in usadas]
    extra = 1000
    while len(lista) < cfg.tomas.intentos:
        if extra not in usadas:
            lista.append(extra)
        extra += 7
    return lista


async def hacer_toma(
    comfy, estado: Estado, tramo: Tramo, carpeta: Path, cfg: Config, bib: Biblioteca, semilla: int
) -> Toma:
    pose = bib.pose(tramo.plano, tramo.pose)
    nombre = f"tomas/{tramo.clave}_s{semilla}"
    destino = carpeta / f"{nombre}.mp4"
    inicio = time.monotonic()
    if not destino.exists():
        await comfy.correr_video(
            cfg.tomas.receta,
            {
                "prompt": prompt_banco(tramo.plano, hojita_de(tramo)["gesto"])
                if tramo.movimiento
                else prompt(tramo.plano),
                "segundos": round(tramo.dura, 3),
                "ancho_1": cfg.tomas.ancho_1,
                "alto_1": cfg.tomas.alto_1,
                "cuadros": cuadros_ltx(tramo.dura, cfg.tomas.fps),
                "semilla": semilla,
                "escala_audio": cfg.tomas.escala_audio,
                "prefijo": "spec830/calabaza",
            },
            {"imagen": bib.archivo(pose), "audio": guia(estado, tramo, carpeta, cfg)}
            | ({"guia": guia_del_muneco(tramo, carpeta)} if tramo.movimiento else {}),
            destino,
            WORKFLOWS,
        )
    segundos = round(time.monotonic() - inicio, 1)
    e = await asyncio.to_thread(escala, destino, pose.cabeza)
    enciende = (
        bool(tramo.movimiento) and await asyncio.to_thread(violeta, destino) > cfg.banco.violeta_max
    )
    await asyncio.to_thread(
        vista, estado, tramo, destino, carpeta, cfg, carpeta / f"{nombre}_ver.mp4"
    )
    toma = Toma(
        semilla=semilla,
        archivo=f"{nombre}.mp4",
        ver=f"{nombre}_ver.mp4",
        escala=e,
        sirve=e <= cfg.tomas.zoom_max and not enciende,
        violeta=enciende,
        segundos=segundos,
    )
    estado.de(tramo).tomas.append(toma)
    return toma


async def completar(
    comfy,
    estado: Estado,
    tramo: Tramo,
    carpeta: Path,
    cfg: Config,
    bib: Biblioteca,
    guardar: Callable[[], None],
) -> None:
    """«Armar las tomas» para un tramo: semillas hasta tener `por_tramo` que sirven."""
    d = estado.de(tramo)
    for semilla in _semillas(estado, tramo, cfg):
        if d.sirven() >= cfg.tomas.por_tramo or d.probadas >= cfg.tomas.intentos:
            return
        await hacer_toma(comfy, estado, tramo, carpeta, cfg, bib, semilla)
        d.probadas += 1
        guardar()


async def otra(
    comfy,
    estado: Estado,
    tramo: Tramo,
    carpeta: Path,
    cfg: Config,
    bib: Biblioteca,
    guardar: Callable[[], None],
) -> Toma:
    """«Otra toma»: una más que sirva (hasta `intentos` semillas); si ninguna, la mejor."""
    nuevas: list[Toma] = []
    for semilla in _semillas(estado, tramo, cfg)[: cfg.tomas.intentos]:
        t = await hacer_toma(comfy, estado, tramo, carpeta, cfg, bib, semilla)
        nuevas.append(t)
        guardar()
        if t.sirve:
            break
    mejor = next((t for t in nuevas if t.sirve), None) or min(
        nuevas, key=lambda t: abs(t.escala - 1)
    )
    mejor.pedida = True
    guardar()
    return mejor
