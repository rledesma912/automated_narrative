"""El armado (Spec-830 C5): el MP4 para mirar y el zip para DaVinci, con las tomas que eligió Lucas.

- Intro: la cortina (la cripta y el título letra por letra, tipo máquina de escribir) → el glitch
  a la primera toma → las tomas (D17). Outro: las tomas → los ojos que se apagan.
- 1920 × 1080 a 24 (D14). La voz en su propia pista y 0,12 s antes (D7, D10); las tomas sin audio.
- FCPXML 1.9 propio (S2): V1 las elegidas, V2 la otra de cada tramo, apagada.
- La cortina y el glitch con PIL (sin numpy); salen iguales en el MP4 y en DaVinci (son clips).
"""

import random
import re
import shutil
import subprocess
from datetime import datetime
from itertools import accumulate
from pathlib import Path
from xml.sax.saxutils import quoteattr

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from src.application.services.calabaza.audio import duracion, ff
from src.application.services.calabaza.config import Biblioteca, Config
from src.application.services.calabaza.estado import Armado, Estado, Toma, Tramo
from src.messages import message

VIOLETA = (190, 95, 255)
CLARO = (240, 232, 220)


# ── la cortina y el glitch ───────────────────────────────────────────────────


def _fuente(cfg: Config, tam: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(cfg.armado.fuente, tam)


def sin_fecha(titulo: str) -> str:
    """El título de la historia: cada versión del relato le agrega « · 2026-11-06 20:07»."""
    return re.sub(r" · \d{4}-\d\d-\d\d \d\d:\d\d$", "", titulo)


def _capa_texto(titulo: str, letras: int, cursor: bool, arriba: float, cfg: Config) -> Image.Image:
    ancho, alto = cfg.armado.ancho, cfg.armado.alto
    capa = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    tam = 112
    while tam > 40 and d.textlength(titulo, font=_fuente(cfg, tam)) > ancho * 0.9:
        tam -= 6
    grande, chica = _fuente(cfg, tam), _fuente(cfg, 44)
    x0, y0 = (ancho - d.textlength(titulo, font=grande)) / 2, alto * 0.52
    if arriba > 0:
        wa = d.textlength(cfg.armado.arriba, font=chica)
        d.text(
            ((ancho - wa) / 2, y0 - 90),
            cfg.armado.arriba,
            font=chica,
            fill=(*VIOLETA, int(255 * arriba)),
        )
    texto = titulo[:letras]
    d.text((x0, y0), texto, font=grande, fill=(*CLARO, 255))
    if cursor:
        xc = x0 + d.textlength(texto, font=grande) + 6
        d.rectangle([xc, y0 + tam * 0.12, xc + tam * 0.46, y0 + tam * 1.14], fill=(*VIOLETA, 230))
    halo = capa.filter(ImageFilter.GaussianBlur(14))
    alfa = halo.getchannel("A").point(lambda v: int(v * 0.6))
    tinte = Image.new("RGBA", (ancho, alto), (*VIOLETA, 0))
    tinte.putalpha(alfa)
    return Image.alpha_composite(tinte, capa)


def cortina(titulo: str, cripta: Path, cfg: Config) -> list[tuple[Image.Image, Image.Image]]:
    """(cuadro, capa del texto con transparencia) para cada cuadro de la cortina: el título letra
    por letra con ritmo irregular y, después de la última, `leer_titulo_s` para leerlo (D17)."""
    a = cfg.armado
    ancho, alto, fps = a.ancho, a.alto, a.fps
    base = Image.eval(
        Image.open(cripta).convert("RGB").resize((ancho, alto), Image.Resampling.LANCZOS),
        lambda v: int(v * a.oscurecer_cripta),
    )
    rnd = random.Random(7)
    tiempos = list(accumulate([0.6, *(a.por_letra_s * rnd.uniform(0.6, 1.5) for _ in titulo)]))
    total = tiempos[-1] + a.leer_titulo_s
    n = round(total * fps)
    out = []
    for k in range(n):
        t = k / fps
        letras = max(0, min(len(titulo), sum(1 for x in tiempos if x <= t) - 1))
        cursor = letras < len(titulo) or int(t * 2.5) % 2 == 0
        arriba = min(1.0, max(0.0, (t - 0.1) / 0.5))
        z = 1 + 0.05 * t / total  # acercamiento lento
        cw, ch = int(ancho / z), int(alto / z)
        cuadro = base.crop(
            ((ancho - cw) // 2, (alto - ch) // 2, (ancho + cw) // 2, (alto + ch) // 2)
        ).resize((ancho, alto), Image.Resampling.BILINEAR)
        capa = _capa_texto(titulo, letras, cursor, arriba, cfg)
        out.append((Image.alpha_composite(cuadro.convert("RGBA"), capa).convert("RGB"), capa))
    return out


def glitch(a: Image.Image, b: Image.Image, n: int, semilla: int = 3) -> list[Image.Image]:
    """De `a` a `b` en n cuadros: colores separados, franjas corridas, ruido y líneas de barrido,
    con el pico en el medio (S2c)."""
    rnd = random.Random(semilla)
    ancho, alto = a.size
    b = b.convert("RGB").resize((ancho, alto))
    out = []
    for k in range(n):
        f = (a if k < n / 2 else b).convert("RGB").copy()
        fuerza = 1 - abs((k + 0.5) / n - 0.5) * 2
        d = int(4 + 36 * fuerza)
        r, g, bl = f.split()
        f = Image.merge("RGB", (ImageChops.offset(r, -d, 0), g, ImageChops.offset(bl, d, 0)))
        for _ in range(int(4 + 14 * fuerza)):
            y, grueso = rnd.randint(0, alto - 10), rnd.randint(6, 70)
            franja = ImageChops.offset(
                f.crop((0, y, ancho, y + grueso)), int(rnd.randint(-160, 160) * fuerza), 0
            )
            if rnd.random() < 0.25 * fuerza:
                franja = Image.blend(franja, Image.new("RGB", franja.size, VIOLETA), 0.6)
            f.paste(franja, (0, y))
        ruido = Image.effect_noise((ancho, alto), 1 + 25 * fuerza).convert("RGB")
        f = ImageChops.add(f, ruido, 1.0, -128 - int(25 * fuerza))
        lineas = Image.new("L", (ancho, alto), 255)
        dl = ImageDraw.Draw(lineas)
        oscuro = int(255 * (1 - 0.25 * fuerza))
        for y in range(0, alto, 3):
            dl.line([(0, y), (ancho, y)], fill=oscuro)
        f = ImageChops.multiply(f, Image.merge("RGB", (lineas, lineas, lineas)))
        out.append(f)
    return out


def escribir(cuadros: list[Image.Image], destino: Path, fps: int, alfa: bool = False) -> None:
    ancho, alto = cuadros[0].size
    codec = (
        ["-c:v", "png", "-pix_fmt", "rgba"]
        if alfa
        else ["-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p"]
    )
    p = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba" if alfa else "rgb24",
         "-s", f"{ancho}x{alto}", "-r", str(fps), "-i", "-", *codec, str(destino)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    assert p.stdin is not None
    for c in cuadros:
        p.stdin.write(c.convert("RGBA" if alfa else "RGB").tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError(f"ffmpeg: no se pudo escribir {destino.name}")


# ── el armado ────────────────────────────────────────────────────────────────


def _a_1080(origen: Path, destino: Path, n: int, cfg: Config) -> None:
    a = cfg.armado
    ff(
        "-i", origen, "-an",
        "-vf", f"scale=-2:{a.alto}:flags=lanczos,crop={a.ancho}:{a.alto},fps={a.fps},"
        "tpad=stop_mode=clone:stop_duration=1,format=yuv420p",
        "-frames:v", n, "-c:v", "libx264", "-crf", 17, "-preset", "medium", "-g", a.fps,
        "-movflags", "+faststart", destino,
    )  # fmt: skip


def otra_de(estado: Estado, tramo: Tramo, elegida: Toma, por_tramo: int) -> Toma:
    """La toma que va en V2: la primera de las que vio Lucas que no es la elegida."""
    return next(
        (t for t in estado.candidatas(tramo, por_tramo) if t.semilla != elegida.semilla), elegida
    )


def armar(
    estado: Estado, carpeta: Path, cfg: Config, bib: Biblioteca, cual: str, titulo: str, slug: str
) -> Armado:
    a = cfg.armado
    fps = a.fps
    trabajo = carpeta / "armando"
    if trabajo.exists():
        shutil.rmtree(trabajo)
    nombre = f"{cual}_{slug}"
    lucas = trabajo / f"{nombre}_para_davinci"
    arch = lucas / "archivos"
    arch.mkdir(parents=True)
    elegidas = []
    for t in estado.tramos:
        e = estado.elegida(t)
        if e is None:
            raise ValueError(
                message("calabaza.faltan_elegir", cantidad=len(estado.faltan_elegir()))
            )
        elegidas.append((t, e, otra_de(estado, t, e, cfg.tomas.por_tramo)))

    piezas: list[tuple[Path, int, int, Path | None]] = []  # archivo, cuadros, offset, la otra (V2)
    pos = 0
    if cual == "intro":
        cuadros = cortina(sin_fecha(titulo), bib.cripta, cfg)
        escribir([c for c, _ in cuadros], trabajo / "cortina.mp4", fps)
        escribir([c for _, c in cuadros], arch / "titulo_alfa.mov", fps, alfa=True)
        png = trabajo / "primer_cuadro.png"
        ff("-i", carpeta / elegidas[0][1].archivo, "-frames:v", 1,
           "-vf", f"scale=-2:{a.alto}:flags=lanczos,crop={a.ancho}:{a.alto}", png)  # fmt: skip
        escribir(
            glitch(cuadros[-1][0], Image.open(png), cfg.armado.glitch_cuadros),
            trabajo / "glitch.mp4",
            fps,
        )
        for p in (trabajo / "cortina.mp4", trabajo / "glitch.mp4"):
            n = round(duracion(p) * fps)
            _a_1080(p, arch / p.name, n, cfg)
            piezas.append((arch / p.name, n, pos, None))
            pos += n
    inicio_voz = pos
    for t, e, o in elegidas:
        n = round((t.desde + t.dura) * fps) - round(t.desde * fps)
        uno = arch / f"toma_{t.n:02d}_{t.pose}_s{e.semilla}.mp4"
        _a_1080(carpeta / e.archivo, uno, n, cfg)
        dos = None
        if o.semilla != e.semilla:
            dos = arch / f"toma_{t.n:02d}_{t.pose}_s{o.semilla}_otra.mp4"
            _a_1080(carpeta / o.archivo, dos, n, cfg)
        piezas.append((uno, n, pos, dos))
        pos += n
    fin_tomas = pos
    if cual == "outro":
        n = round(duracion(bib.ojos_se_apagan) * fps)
        dest = arch / "ojos_se_apagan.mp4"
        _a_1080(bib.ojos_se_apagan, dest, n, cfg)
        piezas.append((dest, n, pos, None))
        pos += n

    voz = arch / "voz_calabaza.wav"
    largo_voz = (fin_tomas - inicio_voz) / fps
    ff("-i", carpeta / estado.voz, "-af", f"atrim=start={a.voz_antes_s},asetpts=PTS-STARTPTS,apad",
       "-t", f"{largo_voz:.6f}", "-c:a", "pcm_s24le", "-ar", 48000, "-ac", 2, voz)  # fmt: skip

    fcpxml = f"{nombre}.fcpxml"
    (lucas / fcpxml).write_text(
        _fcpxml(
            piezas, voz, inicio_voz, fin_tomas, pos, cfg, f"{cual.capitalize()} {sin_fecha(titulo)}"
        ),
        encoding="utf-8",
    )
    mp4 = f"{nombre}.mp4"
    (lucas / "LEEME.txt").write_text(
        message(
            "calabaza.leeme", cual=cual, titulo=sin_fecha(titulo), ancho=a.ancho, alto=a.alto, fps=fps, fcpxml=fcpxml,
            v1=message(f"calabaza.leeme_v1_{cual}"),
            extra=message("calabaza.leeme_extra_intro") if cual == "intro" else "", mp4=mp4,
        ),
        encoding="utf-8",
    )  # fmt: skip
    lista = trabajo / "lista.txt"
    lista.write_text("".join(f"file '{p.resolve()}'\n" for p, _, _, _ in piezas))
    ms = int(inicio_voz / fps * 1000)
    ff("-f", "concat", "-safe", 0, "-i", lista, "-i", voz, "-filter_complex",
       f"[1:a]adelay={ms}|{ms},apad=whole_dur={pos / fps:.3f}[a]", "-map", "0:v", "-map", "[a]",
       "-t", f"{pos / fps:.3f}", "-c:v", "libx264", "-crf", 20, "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", lucas / mp4)  # fmt: skip
    shutil.make_archive(str(lucas), "zip", lucas.parent, lucas.name)

    final = carpeta / "armado"
    if final.exists():
        shutil.rmtree(final)
    final.mkdir()
    shutil.move(str(lucas / mp4), final / mp4)
    zipf = f"{nombre}_para_davinci.zip"
    shutil.move(str(trabajo / zipf), final / zipf)
    shutil.rmtree(trabajo)
    return Armado(
        firma=estado.firma(titulo),
        mp4=f"armado/{mp4}",
        zip=f"armado/{zipf}",
        segundos=round(pos / fps, 2),
        hecho=datetime.now().isoformat(timespec="seconds"),
    )


def _fcpxml(
    piezas, voz: Path, inicio_voz: int, fin_tomas: int, total: int, cfg: Config, proyecto: str
) -> str:
    fps = cfg.armado.fps
    assets: list[str] = []
    ids: dict[Path, str] = {}

    def asset(ruta: Path, n: int, video: bool = True) -> str:
        if ruta not in ids:
            ids[ruta] = f"a{len(ids) + 1}"
            av = (
                'hasVideo="1" hasAudio="0" format="r1"'
                if video
                else 'hasVideo="0" hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"'
            )
            assets.append(
                f'<asset id="{ids[ruta]}" name="{ruta.stem}" start="0s" duration="{n}/{fps}s" {av}>'
                f'<media-rep kind="original-media" src={quoteattr(ruta.resolve().as_uri())}/></asset>'
            )
        return ids[ruta]

    clips = []
    voz_puesta = False
    largo_voz = fin_tomas - inicio_voz
    for ruta, n, offset, dos in piezas:
        hijos = ""
        if offset >= inicio_voz and offset < fin_tomas:
            if dos is not None:
                hijos += (
                    f'\n  <asset-clip ref="{asset(dos, n)}" lane="1" name="{dos.stem}" offset="{offset}/{fps}s" '
                    f'start="0s" duration="{n}/{fps}s" enabled="0"/>'
                )
            if not voz_puesta:
                hijos += (
                    f'\n  <asset-clip ref="{asset(voz, largo_voz, False)}" lane="-1" name="voz_calabaza" '
                    f'offset="{offset}/{fps}s" start="0s" duration="{largo_voz}/{fps}s" audioRole="dialogue"/>'
                )
                voz_puesta = True
        clips.append(
            f'<asset-clip ref="{asset(ruta, n)}" name="{ruta.stem}" offset="{offset}/{fps}s" start="0s" '
            f'duration="{n}/{fps}s" format="r1">{hijos}{chr(10) if hijos else ""}</asset-clip>'
        )
    a = cfg.armado
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.9">
<resources><format id="r1" name="FFVideoFormat{a.alto}p{fps}" frameDuration="1/{fps}s" width="{a.ancho}" height="{a.alto}"/>
{chr(10).join(assets)}
</resources>
<library><event name="La Calabaza"><project name={quoteattr(proyecto)}>
<sequence format="r1" duration="{total}/{fps}s" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k"><spine>
{chr(10).join(clips)}
</spine></sequence></project></event></library>
</fcpxml>
'''
