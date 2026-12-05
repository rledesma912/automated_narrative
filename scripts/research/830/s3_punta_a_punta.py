"""S3: el intro y el outro de «El monte prohibido» punta a punta (Spec-830 §3.1, 2026-12-05).

Todo lo aprobado junto, como lo va a hacer el sitio:
- **La voz** `calabaza-grave` (D15) y **el plan** de S2d (una toma por oración, cortes en silencios).
- **Las poses** de la biblioteca (S4, `s4_eleccion.yaml`, cripta 22): cada toma arranca de una pose de su
  plano y nunca la misma que la toma anterior de ese plano.
- **Dos tomas por tramo** (D13, semillas 11 y 23) con la boca intermedia, euler y el costado girando a cámara.
- **El intro:** los ojos que se encienden → la cortina con el título letra por letra → el glitch → las tomas.
  **El outro:** las tomas → los ojos que se apagan.
- **Salida:** un MP4 de cada uno (con las tomas A, para mirarlo) y un zip para DaVinci con el FCPXML:
  las tomas A en V1, las B en V2 apagadas (Lucas elige), la voz en su pista (D10), 1920 × 1080 a 24.
- **Se mide** el tiempo de GPU de cada toma (para `estimated_seconds`).
Sin FX: el banco está vacío.

    set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 \\
    uv run --with numpy python scripts/research/830/s3_punta_a_punta.py tomas [intro|outro]
    uv run --with numpy python scripts/research/830/s3_punta_a_punta.py armar [intro|outro]
"""
import asyncio
import json
import shutil
import sys
import time
from pathlib import Path
from xml.sax.saxutils import quoteattr

import yaml
from PIL import Image

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810"), str(AQUI)]
import arnes as A  # noqa: E402
import s2c_titulos as T  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s0v_video import FUERTE  # noqa: E402
from s1b_guia import dura, ff  # noqa: E402
from s1f_calma import EXTRA as EXTRA_CALMA  # noqa: E402
from s1i_boca_media import PROMPT  # noqa: E402

OUT = AQUI / "salidas/s3"
S2D = AQUI / "salidas/s2d"
S4 = AQUI / "salidas/s4"
ELECCION = yaml.safe_load((AQUI / "s4_eleccion.yaml").read_text())
CRIPTA = AQUI / "salidas/s0v" / f"{ELECCION['cripta']}.png"
FPS, ANTES = 24, 0.12
SEMILLAS = {"A": 11, "B": 23}
EXTRA = {
    "medio": EXTRA_CALMA["medio"],
    "cerca": EXTRA_CALMA["cerca"],
    "lado": " Seen from the side, he turns his face toward the camera as he talks.",
}
POR_PLANO = {
    "medio": ["bienvenida", "quieto", "capa", "divertido"],
    "cerca": ["senala", "secreto", "pensativo"],
    "lado": ["costado"],
}
TITULO = "El monte prohibido"


def plan(cual: str) -> list[dict]:
    """El plan de S2d con la pose de cada toma: la siguiente de su plano, en ronda."""
    tramos = json.loads((S2D / f"plan_{cual}.json").read_text())
    usadas = {p: 0 for p in POR_PLANO}
    for t in tramos:
        lista = POR_PLANO[t["plano"]]
        t["pose"] = lista[usadas[t["plano"]] % len(lista)]
        usadas[t["plano"]] += 1
    return tramos


# ── las tomas ────────────────────────────────────────────────────────────────
async def tomas(cual: str) -> None:
    d = OUT / cual / "crudas"
    d.mkdir(parents=True, exist_ok=True)
    voz = S2D / f"voz_{cual}" / "master.wav"
    registro = OUT / cual / "tiempos.json"
    tiempos = json.loads(registro.read_text()) if registro.exists() else {}
    c = A.ClienteVideo()
    await c.liberar()
    for t in plan(cual):
        s = t["dura"]
        guia = d / f"guia_{t['n']}.wav"
        if not guia.exists():
            ff("-ss", f"{t['desde']:.3f}", "-t", f"{s:.3f}", "-i", voz, "-af", f"apad,{FUERTE}",
               "-t", f"{s:.3f}", "-ac", 1, "-ar", A.SR, "-sample_fmt", "s16", guia)
        for letra, semilla in SEMILLAS.items():
            toma = d / f"toma_{t['n']}{letra}.mp4"
            if toma.exists():
                continue
            r = await c.clip("ltx", {"prompt": PROMPT + EXTRA[t["plano"]], "segundos": round(s, 3), "ancho_1": 416,
                                     "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": semilla,
                                     "prefijo": f"spec830/s3_{cual}_{t['n']}{letra}"},
                             {"imagen": S4 / "elegidas" / f"{t['pose']}_ltx.png", "audio": guia}, toma)
            tiempos[f"{t['n']}{letra}"] = {"segundos_video": s, **r}
            registro.write_text(json.dumps(tiempos, indent=1))
            print(cual, t["n"], letra, t["pose"], r, flush=True)
    await c.liberar()


# ── las cortinas ─────────────────────────────────────────────────────────────
def cortina_intro(d: Path, primera: Path) -> list[Path]:
    """Los ojos que se encienden → el título letra por letra (cripta elegida) → el glitch a la toma 1."""
    T.W, T.H = 1920, 1080
    T.fondo = lambda: Image.eval(Image.open(CRIPTA).convert("RGB").resize((1920, 1080), Image.LANCZOS),
                                 lambda v: int(v * 0.7))
    T.TITULO = TITULO
    cortina = [c for c, _ in T.cortina_cuadros()]
    T.escribir(cortina, d / "cortina.mp4")
    T.escribir([t for _, t in T.cortina_cuadros()], d / "titulo_alfa.mov", alfa=True)
    png = d / "primer_cuadro.png"
    ff("-i", primera, "-frames:v", 1, "-vf", "scale=-2:1080:flags=lanczos,crop=1920:1080", png)
    T.escribir(T.glitch(cortina[-1], Image.open(png).convert("RGB")), d / "glitch.mp4")
    return [S4 / "ojos_se_encienden.mp4", d / "cortina.mp4", d / "glitch.mp4"]


# ── el armado ────────────────────────────────────────────────────────────────
def a_1080(origen: Path, destino: Path, n: int) -> None:
    ff("-i", origen, "-an",
       "-vf", "scale=-2:1080:flags=lanczos,crop=1920:1080,fps=24,tpad=stop_mode=clone:stop_duration=1,format=yuv420p",
       "-frames:v", n, "-c:v", "libx264", "-crf", 17, "-preset", "slow", "-g", 24, "-movflags", "+faststart", destino)


def armar(cual: str) -> None:
    lucas = OUT / f"{cual}_el_monte_prohibido_para_davinci"
    if lucas.exists():
        shutil.rmtree(lucas)
    arch = lucas / "archivos"
    arch.mkdir(parents=True)
    tramos = plan(cual)
    crudas = OUT / cual / "crudas"
    # las piezas fijas de antes y de después (ya a 1920 × 1080 y 24)
    antes = cortina_intro(OUT / cual, crudas / "toma_1A.mp4") if cual == "intro" else []
    despues = [S4 / "ojos_se_apagan.mp4"] if cual == "outro" else []
    piezas = []  # (id, nombre, archivo, cuadros, offset, B opcional)
    pos = 0
    for p in antes:
        n = round(dura(p) * FPS)
        dest = arch / p.name.replace(".mp4", ".mp4")
        a_1080(p, dest, n)
        piezas.append((dest.stem, dest, n, pos, None))
        pos += n
    inicio_voz = pos
    for t in tramos:
        a, b = round(t["desde"] * FPS), round(t["hasta"] * FPS)
        n = b - a
        tomas = {}
        for letra in SEMILLAS:
            dest = arch / f"toma_{t['n']:02d}{letra}_{t['pose']}.mp4"
            a_1080(crudas / f"toma_{t['n']}{letra}.mp4", dest, n)
            tomas[letra] = dest
        piezas.append((tomas["A"].stem, tomas["A"], n, pos, tomas["B"]))
        pos += n
    for p in despues:
        n = round(dura(p) * FPS)
        dest = arch / p.name
        a_1080(p, dest, n)
        piezas.append((dest.stem, dest, n, pos, None))
        pos += n
    if cual == "intro":
        shutil.copy(OUT / cual / "titulo_alfa.mov", arch / "titulo_alfa.mov")
    # la voz: 0,12 s antes (D7), en su pista (D10), desde donde arrancan las tomas
    voz = arch / "voz_calabaza.wav"
    largo_voz = (pos - inicio_voz) / FPS
    ff("-i", S2D / f"voz_{cual}" / "master.wav", "-af", f"atrim=start={ANTES},asetpts=PTS-STARTPTS,apad",
       "-t", f"{largo_voz:.6f}", "-c:a", "pcm_s24le", "-ar", 48000, "-ac", 2, voz)
    # FCPXML: V1 las piezas y las tomas A; V2 las B apagadas sobre su A; la voz conectada a la primera toma
    assets, ids = [], {}

    def asset(ruta: Path, n: int, video: bool = True) -> str:
        if ruta not in ids:
            ids[ruta] = f"a{len(ids) + 1}"
            av = ('hasVideo="1" hasAudio="0" format="r1"' if video else
                  'hasVideo="0" hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"')
            assets.append(f'<asset id="{ids[ruta]}" name="{ruta.stem}" start="0s" duration="{n}/24s" {av}>'
                          f'<media-rep kind="original-media" src={quoteattr(ruta.resolve().as_uri())}/></asset>')
        return ids[ruta]

    clips = []
    voz_puesta = False
    for nombre, ruta, n, offset, b in piezas:
        hijos = ""
        if b is not None:
            hijos += (f'\n  <asset-clip ref="{asset(b, n)}" lane="1" name="{b.stem}" offset="{offset}/24s" start="0s" '
                      f'duration="{n}/24s" enabled="0"/>')
            if not voz_puesta:
                hijos += (f'\n  <asset-clip ref="{asset(voz, pos - inicio_voz, False)}" lane="-1" name="voz_calabaza" '
                          f'offset="{offset}/24s" start="0s" duration="{pos - inicio_voz}/24s" audioRole="dialogue"/>')
                voz_puesta = True
        clips.append(f'<asset-clip ref="{asset(ruta, n)}" name="{nombre}" offset="{offset}/24s" start="0s" '
                     f'duration="{n}/24s" format="r1">{hijos}{chr(10) if hijos else ""}</asset-clip>')
    nombre_proy = f"{cual.capitalize()} El monte prohibido"
    (lucas / f"{cual}_el_monte_prohibido.fcpxml").write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.9">
<resources><format id="r1" name="FFVideoFormat1080p24" frameDuration="1/24s" width="1920" height="1080"/>
{chr(10).join(assets)}
</resources>
<library><event name="La Calabaza"><project name="{nombre_proy}">
<sequence format="r1" duration="{pos}/24s" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k"><spine>
{chr(10).join(clips)}
</spine></sequence></project></event></library>
</fcpxml>
''')
    (lucas / "LEEME.txt").write_text(
        f"El {cual} de «El monte prohibido», para DaVinci Resolve (1920 × 1080, 24 cuadros).\n\n"
        "1. Descomprimí todo en una carpeta (dejá «archivos» al lado del .fcpxml).\n"
        f"2. En DaVinci: Archivo → Importar → Línea de tiempo… y elegí {cual}_el_monte_prohibido.fcpxml.\n"
        "3. Si dice que faltan archivos: «Volver a vincular» (Relink) y señalá la carpeta «archivos».\n\n"
        "Qué vas a ver:\n"
        "- V1: " + ("los ojos que se encienden, la cortina con el título, el glitch y " if cual == "intro" else "")
        + "las tomas A de la Calabaza" + (" y los ojos que se apagan" if cual == "outro" else "") + ".\n"
        "- V2: las tomas B, **apagadas**, encima de su A. Para quedarte con una B, activala (o subila a V1).\n"
        "  Si tu DaVinci las muestra prendidas, apagá la pista V2 entera para ver las A.\n"
        "- A1: la voz de la Calabaza entera, aparte: podés mover o cambiar tomas sin tocarla.\n"
        + ("- En «archivos» también va titulo_alfa.mov: el título con transparencia, por si lo querés en su pista.\n"
           if cual == "intro" else "")
        + "\nSin FX todavía: salen del banco cuando los compartan.\n"
        f"También va {cual}_el_monte_prohibido.mp4 para verlo armado (con las A).\n")
    # el MP4 con las A
    lista = OUT / cual / "lista.txt"
    lista.write_text("".join(f"file '{r.resolve()}'\n" for _, r, _, _, _ in piezas))
    ms = int(inicio_voz / FPS * 1000)
    mp4 = lucas / f"{cual}_el_monte_prohibido.mp4"
    ff("-f", "concat", "-safe", 0, "-i", lista, "-i", voz, "-filter_complex",
       f"[1:a]adelay={ms}|{ms},apad=whole_dur={pos / FPS:.3f}[a]", "-map", "0:v", "-map", "[a]",
       "-t", f"{pos / FPS:.3f}", "-c:v", "libx264", "-crf", 20, "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", mp4)
    zipf = shutil.make_archive(str(lucas), "zip", lucas.parent, lucas.name)
    print(json.dumps({"cual": cual, "cuadros": pos, "segundos": round(pos / FPS, 2), "mp4": round(dura(mp4), 2),
                      "zip_mb": round(Path(zipf).stat().st_size / 2**20, 1)}), flush=True)


if __name__ == "__main__":
    paso, cuales = sys.argv[1], sys.argv[2:] or ["intro", "outro"]
    t0 = time.time()
    for cual in cuales:
        if paso == "plan":
            print(cual, [(t["n"], t["plano"], t["pose"]) for t in plan(cual)])
        elif paso == "tomas":
            asyncio.run(tomas(cual))
        elif paso == "armar":
            armar(cual)
    print("listo en", round(time.time() - t0), "s", flush=True)
