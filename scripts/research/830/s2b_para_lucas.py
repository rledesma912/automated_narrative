"""S2b: el intro de «El monte prohibido» para que Lucas lo abra en su DaVinci (2026-12-05).

Lo decidido hasta hoy: la voz `calabaza-grave` de audiogen producción (D15), la boca intermedia
con `euler` (D8), el costado girando a cámara (D12), la voz 0,12 s antes (D7), 1920 × 1080 a 24 (D14)
y **la voz en su propia pista, las tomas sin audio** (D10, lo que se prueba).
Lucas usa Windows: su DaVinci gratis lee H.264, así que las tomas van en MP4 (en Linux harían falta DNxHR).
Una toma por tramo (D13 pide dos: acá alcanza una para probar el proyecto).

    uv run python scripts/research/830/s2b_para_lucas.py voz     # pide la voz (audiogen prd)
    uv run python scripts/research/830/s2b_para_lucas.py tomas   # LTX (ComfyUI)
    uv run python scripts/research/830/s2b_para_lucas.py armar   # DaVinci: .mov, voz, FCPXML, zip; y el MP4
"""
import asyncio
import json
import shutil
import sys
import time
import wave
from pathlib import Path
from xml.sax.saxutils import quoteattr

import httpx

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810"), str(AQUI)]
import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s0v_video import FUERTE  # noqa: E402
from s1b_guia import dura, ff  # noqa: E402
from s1f_calma import EXTRA as EXTRA_CALMA  # noqa: E402
from s1i_boca_media import PROMPT  # noqa: E402
from s1_voz import AUDIOGEN, oraciones, textos  # noqa: E402

API = "http://localhost:8020/api/v1"  # audiogen producción
OUT = AQUI / "salidas/s2b"
VOZ = OUT / "voz"
FPS, ANTES, COLA = 24, 0.12, 0.9
PLANOS = ["medio", "cerca", "lado", "cerca", "medio"]
EXTRA = {
    "medio": EXTRA_CALMA["medio"],
    "cerca": EXTRA_CALMA["cerca"],
    "lado": " Seen from the side, he turns his face toward the camera as he talks.",
}
LUCAS = OUT / "intro_el_monte_prohibido_para_davinci"


def pedir_voz() -> None:
    if (VOZ / "master.wav").exists():
        return
    md = "[motor=qwen3]\n[voice=calabaza-grave]\n" + "\n".join(oraciones(textos()["intro"])) + "\n"
    r = httpx.post(f"{API}/jobs", json={"markdown_content": md, "project_name": "s830_lucas_intro"}, timeout=30)
    r.raise_for_status()
    job = r.json()["id"]
    t0 = time.time()
    while True:
        j = httpx.get(f"{API}/jobs/{job}", timeout=30).json()
        if j["status"] in ("completed", "done", "failed", "error"):
            break
        time.sleep(3)
    if j.get("failed_segments") or j["status"] in ("failed", "error"):
        raise RuntimeError(j)
    salida = Path(j["output_path"])
    if not salida.exists():
        salida = AUDIOGEN / "output" / Path(*salida.parts[salida.parts.index("output") + 1 :])
    shutil.copytree(salida if salida.is_dir() else salida.parent, VOZ, dirs_exist_ok=True)
    print("voz", round(time.time() - t0, 1), "s", flush=True)


def tramos() -> list[tuple[float, float]]:
    """(desde, hasta) de cada oración en el master: segmento + el silencio hasta la siguiente."""
    segs = sorted((VOZ / "segments").glob("*.wav"))
    largos = []
    for s in segs:
        with wave.open(str(s)) as w:
            largos.append(w.getnframes() / w.getframerate())
    total = dura(VOZ / "master.wav")
    pausa = (total - sum(largos)) / (len(largos) - 1)
    out, t = [], 0.0
    for i, d in enumerate(largos):
        fin = t + d + (pausa if i < len(largos) - 1 else COLA)
        out.append((t, fin))
        t += d + pausa
    return out


async def generar_tomas() -> None:
    c = A.ClienteVideo()
    await c.liberar()
    for i, ((desde, hasta), plano) in enumerate(zip(tramos(), PLANOS), start=1):
        toma = OUT / f"toma_{i}_crudo.mp4"
        if toma.exists():
            continue
        s = hasta - desde
        guia = OUT / f"guia_{i}.wav"
        ff("-ss", f"{desde:.3f}", "-t", f"{s:.3f}", "-i", VOZ / "master.wav", "-af", f"apad,{FUERTE}",
           "-t", f"{s:.3f}", "-ac", 1, "-ar", A.SR, "-sample_fmt", "s16", guia)
        r = await c.clip("ltx", {"prompt": PROMPT + EXTRA[plano], "segundos": round(s, 3), "ancho_1": 416,
                                 "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": 11,
                                 "prefijo": f"spec830/s2b_{i}"},
                         {"imagen": AQUI / f"salidas/s0v/plano_{plano}.png", "audio": guia}, toma)
        print(i, plano, r, flush=True)
    await c.liberar()


def armar() -> None:
    if LUCAS.exists():
        shutil.rmtree(LUCAS)
    archivos = LUCAS / "archivos"
    archivos.mkdir(parents=True)
    assets, spine, pos = [], [], 0
    for i, ((desde, hasta), plano) in enumerate(zip(tramos(), PLANOS), start=1):
        n = round((hasta - desde) * FPS)
        mov = archivos / f"toma_{i}_{plano}.mp4"
        ff("-i", OUT / f"toma_{i}_crudo.mp4", "-an",
           "-vf", "scale=-2:1080:flags=lanczos,crop=1920:1080,fps=24,tpad=stop_mode=clone:stop_duration=1,format=yuv420p",
           "-frames:v", n, "-c:v", "libx264", "-crf", 14, "-preset", "slow", "-g", 24, "-movflags", "+faststart", mov)
        assets.append(
            f'<asset id="a{i}" name="{mov.stem}" start="0s" duration="{n}/24s" hasVideo="1" hasAudio="0" format="r1">'
            f'<media-rep kind="original-media" src={quoteattr(mov.resolve().as_uri())}/></asset>')
        spine.append((i, mov.stem, pos, n))
        pos += n
    # D7 + D10: la voz entera, 0,12 s antes, en su pista, del largo exacto de las tomas
    voz = archivos / "voz_calabaza.wav"
    ff("-i", VOZ / "master.wav", "-af", f"atrim=start={ANTES},asetpts=PTS-STARTPTS,apad",
       "-t", f"{pos / FPS:.6f}", "-c:a", "pcm_s24le", "-ar", 48000, "-ac", 2, voz)
    assets.append(
        f'<asset id="v" name="voz_calabaza" start="0s" duration="{pos}/24s" hasVideo="0" hasAudio="1" '
        f'audioSources="1" audioChannels="2" audioRate="48000"><media-rep kind="original-media" src={quoteattr(voz.resolve().as_uri())}/></asset>')
    clips = []
    for i, nombre, offset, n in spine:
        hijo = ('\n  <asset-clip ref="v" lane="-1" name="voz_calabaza" offset="0s" start="0s" '
                f'duration="{pos}/24s" audioRole="dialogue"/>\n') if i == 1 else ""
        clips.append(f'<asset-clip ref="a{i}" name="{nombre}" offset="{offset}/24s" start="0s" duration="{n}/24s" format="r1">{hijo}</asset-clip>')
    (LUCAS / "intro_el_monte_prohibido.fcpxml").write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.9">
<resources><format id="r1" name="FFVideoFormat1080p24" frameDuration="1/24s" width="1920" height="1080"/>
{chr(10).join(assets)}
</resources>
<library><event name="La Calabaza"><project name="Intro El monte prohibido">
<sequence format="r1" duration="{pos}/24s" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k"><spine>
{chr(10).join(clips)}
</spine></sequence></project></event></library>
</fcpxml>
''')
    (LUCAS / "LEEME.txt").write_text(
        "El intro de «El monte prohibido», para DaVinci Resolve (1920 × 1080, 24 cuadros).\n\n"
        "1. Descomprimí todo en una carpeta (dejá «archivos» al lado del .fcpxml).\n"
        "2. En DaVinci: Archivo → Importar → Línea de tiempo… y elegí intro_el_monte_prohibido.fcpxml.\n"
        "3. Si dice que faltan archivos: elegí «Volver a vincular» (Relink) y señalá la carpeta «archivos».\n\n"
        "Qué vas a ver:\n"
        "- Pista de video: las 5 tomas de la Calabaza, una por oración, sin sonido.\n"
        "- Pista de audio: la voz entera de la Calabaza (calabaza-grave), aparte.\n"
        "  Podés mover, recortar o cambiar una toma sin tocar la voz.\n\n"
        "Contanos: ¿se abrió bien? ¿las tomas y la voz están en su lugar y en sincronía? ¿la podés editar?\n"
        "También va intro_el_monte_prohibido.mp4 para verlo armado.\n")
    # El MP4 armado, para mirarlo sin DaVinci
    lista = OUT / "lista.txt"
    lista.write_text("".join(f"file '{m.resolve()}'\n" for m in sorted(archivos.glob("toma_*.mp4"))))
    mp4 = LUCAS / "intro_el_monte_prohibido.mp4"
    ff("-f", "concat", "-safe", 0, "-i", lista, "-i", voz, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
       "-crf", 18, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", mp4)
    zipf = shutil.make_archive(str(LUCAS), "zip", LUCAS.parent, LUCAS.name)
    print(json.dumps({"cuadros": pos, "segundos": round(pos / FPS, 2), "mp4": round(dura(mp4), 2), "zip": zipf}), flush=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    paso = sys.argv[1]
    if paso == "voz":
        pedir_voz()
        print(tramos())
    elif paso == "tomas":
        asyncio.run(generar_tomas())
    elif paso == "armar":
        armar()
