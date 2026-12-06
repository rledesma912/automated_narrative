"""S3 v3: las tomas sueltas en el tablero, Lucas elige y se arma solo el editable (2026-12-05).

Lo de S3 v2 (D16–D18: el texto primero, sin costado, sin primerísimo primer plano) con la compuerta del
audio (D20, receta `ltx_boca`). El puente hasta la §5.2 del sitio:

- `tomas`: por tramo, dos tomas con semillas distintas; se descarta sola solo la que se corre o se acerca
  (`escala` > 1,25; hasta 4 semillas). La medición de la boca no decide (D20).
- `publicar`: cada toma suelta en el tablero, 1920 × 1080 con la voz de su tramo (ya 0,12 s antes, D7),
  una fila por tramo con su texto. Lucas marca «Me gusta» en la que quiere; «No va» en las dos = otra.
- `armar`: lee las opiniones de esa entrega y arma el zip para DaVinci con las elegidas en V1 (la otra en
  V2, apagada) y el MP4. Si falta elegir algún tramo, lo dice y no arma (salvo `--igual`, que usa la A).
- `otra <cual> <n>`: una toma nueva para un tramo (la siguiente semilla) y la vuelve a publicar.

    set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 \\
    uv run --with numpy python scripts/research/830/s3v3_lucas_elige.py tomas|publicar|armar [intro|outro] [--igual]
"""
import asyncio
import json
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import yaml

AQUI = Path(__file__).parent
RAIZ = AQUI.parents[2]
sys.path[:0] = [str(RAIZ), str(AQUI.parent / "810"), str(AQUI)]
import arnes as A  # noqa: E402
import s3_punta_a_punta as S3  # noqa: E402
import s3v2_reglas as R  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s0v_video import FUERTE  # noqa: E402
from s1b_guia import ff  # noqa: E402
from s1i_boca_media import PROMPT  # noqa: E402

OUT = AQUI / "salidas/s3v3"
SEMILLAS = [11, 23, 37, 53, 71, 89]
POR_TRAMO = 2
RECETA, ESCALA_AUDIO = "ltx_boca", 0.93
FECHA = "2026-12-05"
DB = RAIZ / "data/dev/stories.db"
# La pose «Divertido» tiene la boca cerrada: una raya negra larga de punta a punta. LTX la sigue
# dibujando en la toma (intro 6, outro 6 y 11: las cuatro tomas, Lucas, 2026-12-06). Va «Bienvenida».
CAMBIO_POSE = {"divertido": "bienvenida"}


def plan(cual: str) -> list[dict]:
    tramos = R.plan(cual)
    for t in tramos:
        t["pose"] = CAMBIO_POSE.get(t["pose"], t["pose"])
    return tramos


def entrega_id(cual: str) -> str:
    return f"{FECHA}-calabaza-elegi-las-tomas-{cual}"


def registro(cual: str) -> tuple[Path, dict]:
    p = OUT / cual / "registro.json"
    return p, (json.loads(p.read_text()) if p.exists() else {})


# ── tomas ────────────────────────────────────────────────────────────────────
async def generar(c, cual: str, t: dict, reg: dict, cuantas: int) -> None:
    """Agrega tomas al tramo hasta tener `cuantas` que no se corren ni se acercan."""
    d = OUT / cual / "intentos"
    d.mkdir(parents=True, exist_ok=True)
    n, s = str(t["n"]), t["dura"]
    guia = d / f"guia_{n}.wav"
    if not guia.exists():
        voz = S3.S2D / f"voz_{cual}" / "master.wav"
        ff("-ss", f"{t['desde']:.3f}", "-t", f"{s:.3f}", "-i", voz, "-af", f"apad,{FUERTE}",
           "-t", f"{s:.3f}", "-ac", 1, "-ar", A.SR, "-sample_fmt", "s16", guia)
    reg.setdefault(n, {"pose": t["pose"], "plano": t["plano"], "texto": t["texto"], "intentos": {}})
    if reg[n]["pose"] != t["pose"]:  # cambió la pose: las tomas de antes quedan, pero ya no se muestran
        for v in reg[n]["intentos"].values():
            if v["sirve"]:
                v["sirve"], v["descartada"] = False, f"pose {reg[n]['pose']}: la boca es una raya dibujada"
        reg[n]["pose"] = t["pose"]
    for semilla in SEMILLAS:
        if sum(1 for v in reg[n]["intentos"].values() if v["sirve"]) >= cuantas:
            return
        if str(semilla) in reg[n]["intentos"]:
            continue
        toma = d / f"toma_{n}_s{semilla}.mp4"
        r = await c.clip(RECETA, {"prompt": PROMPT + R.EXTRA[t["plano"]], "segundos": round(s, 3), "ancho_1": 416,
                                  "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": semilla,
                                  "escala_audio": ESCALA_AUDIO, "prefijo": f"spec830/s3v3_{cual}_{n}_{semilla}"},
                         {"imagen": R.entrada(t["pose"], t["plano"]), "audio": guia}, toma)
        esc = R.escala(toma, t["pose"], t["plano"])
        reg[n]["intentos"][str(semilla)] = {"segundos_video": s, **r, "escala": esc, "sirve": esc <= R.ZOOM_MAX}
        print(cual, n, t["pose"], semilla, r["segundos"], "escala", esc, flush=True)


async def tomas(cual: str) -> None:
    c = A.ClienteVideo()
    await c.liberar()
    p, reg = registro(cual)
    for t in plan(cual):
        await generar(c, cual, t, reg, POR_TRAMO)
        p.write_text(json.dumps(reg, indent=1, ensure_ascii=False))
    await c.liberar()


def candidatas(reg: dict, n: str) -> list[str]:
    """Las semillas que se muestran: las que sirven, en el orden en que salieron."""
    return [s for s, v in reg[n]["intentos"].items() if v["sirve"]]


def nombre(cual: str, n: str, semilla: str) -> str:
    return f"{cual}_{int(n):02d}_s{semilla}.mp4"


# ── publicar ─────────────────────────────────────────────────────────────────
def publicar(cual: str, reemplazar: bool = False) -> None:
    _, reg = registro(cual)
    e = RAIZ / "tmp/calabaza-s3v3" / entrega_id(cual)
    e.mkdir(parents=True, exist_ok=True)
    voz = S3.S2D / f"voz_{cual}" / "master.wav"
    filas = []
    for t in plan(cual):
        n = str(t["n"])
        imgs = []
        for k, semilla in enumerate(candidatas(reg, n)):
            dest = e / nombre(cual, n, semilla)
            if not dest.exists():  # la voz del tramo, ya 0,12 s antes (como en el editable)
                ff("-i", OUT / cual / "intentos" / f"toma_{n}_s{semilla}.mp4",
                   "-ss", f"{t['desde'] + S3.ANTES:.3f}", "-t", f"{t['dura']:.3f}", "-i", voz,
                   "-map", "0:v", "-map", "1:a", "-vf", "scale=-2:1080:flags=lanczos,crop=1920:1080,format=yuv420p",
                   "-c:v", "libx264", "-crf", 20, "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", dest)
            imgs.append({"archivo": dest.name, "leyenda": f"Toma {chr(65 + k)}"})
        filas.append({"titulo": f"Tramo {n} · {'Plano medio' if t['plano'] == 'medio' else 'Primer plano'} · «{t['texto']}»",
                      "imagenes": imgs})
    total = len(filas)
    (e / "entrega.yaml").write_text(yaml.safe_dump({
        "titulo": f"Lucas elige las tomas: el {cual} de «El monte prohibido»",
        "proyecto": "calabaza",
        "que_mirar": (
            f"Las tomas del {cual} **sueltas**, con la compuerta del audio abierta (la boca que les gustó), cada una con "
            f"su voz. Son {total} tramos, en orden, con lo que dice cada uno.\n\n"
            "**Lucas:** en cada tramo, **«Me gusta» en la toma que va** (una sola por tramo). Si ninguna sirve, "
            "**«No va» en todas** y hago otra para ese tramo. Con eso armo **solo el editable para DaVinci**, con "
            "tus tomas.\n\n"
            "**Para que no se mezcle:** en esta entrada marca solo Lucas (las opiniones no tienen nombre)."
            + ("\n\nEl intro arranca con el título y el glitch (no se eligen: van solos)." if cual == "intro" else
               "\n\nEl outro termina con los ojos que se apagan (no se eligen: van solos).")),
        "filas": filas,
    }, allow_unicode=True, sort_keys=False))
    out = subprocess.run(["uv", "run", "python", "-m", "src", "tablero", "publicar", str(e)]
                         + (["--reemplazar"] if reemplazar else []), cwd=RAIZ, capture_output=True, text=True)
    print((out.stdout or out.stderr).strip().splitlines()[-1], flush=True)


# ── armar ────────────────────────────────────────────────────────────────────
def elecciones(cual: str) -> dict[str, dict[str, int]]:
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        filas = conn.execute("SELECT archivo, tipo FROM tablero_opinion WHERE entrega = ?", (entrega_id(cual),)).fetchall()
    finally:
        conn.close()
    votos: dict[str, dict[str, int]] = {}
    for archivo, tipo in filas:
        votos.setdefault(archivo, {"me_gusta": 0, "no_va": 0, "nota": 0})[tipo] += 1
    return votos


def armar(cual: str, igual: bool = False) -> None:
    _, reg = registro(cual)
    votos = elecciones(cual)
    d = OUT / cual
    (d / "crudas").mkdir(parents=True, exist_ok=True)
    faltan, rehacer, eleccion = [], [], {}
    for t in plan(cual):
        n = str(t["n"])
        cands = candidatas(reg, n)
        puntos = {s: votos.get(nombre(cual, n, s), {}).get("me_gusta", 0) - votos.get(nombre(cual, n, s), {}).get("no_va", 0)
                  for s in cands}
        gustan = [s for s in cands if votos.get(nombre(cual, n, s), {}).get("me_gusta", 0) > 0]
        if gustan:
            elegida = max(gustan, key=lambda s: puntos[s])
        elif cands and all(votos.get(nombre(cual, n, s), {}).get("no_va", 0) > 0 for s in cands):
            rehacer.append(n)
            elegida = cands[0]
        else:
            faltan.append(n)
            elegida = cands[0]
        otra = next((s for s in cands if s != elegida), elegida)
        eleccion[n] = {"elegida": elegida, "otra": otra}
        for letra, s in (("A", elegida), ("B", otra)):
            shutil.copy(d / "intentos" / f"toma_{n}_s{s}.mp4", d / "crudas" / f"toma_{n}{letra}.mp4")
    print(json.dumps({"faltan_elegir": faltan, "ninguna_sirve": rehacer}), flush=True)
    if (faltan or rehacer) and not igual:
        print("No armo: falta elegir o rehacer tramos (con --igual uso la primera).", flush=True)
        return
    (d / "eleccion.json").write_text(json.dumps(eleccion, indent=1))
    S3.OUT, S3.plan, S3.cortina_intro = OUT, plan, R.cortina_texto
    S3.armar(cual)


async def otra(cual: str, n: int) -> None:
    c = A.ClienteVideo()
    await c.liberar()
    p, reg = registro(cual)
    t = next(x for x in plan(cual) if x["n"] == n)
    await generar(c, cual, t, reg, len(candidatas(reg, str(n))) + 1)
    p.write_text(json.dumps(reg, indent=1, ensure_ascii=False))
    await c.liberar()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    paso, resto = args[0], args[1:]
    t0 = time.time()
    if paso == "otra":
        asyncio.run(otra(resto[0], int(resto[1])))
        publicar(resto[0], reemplazar=True)
    else:
        for cual in resto or ["intro", "outro"]:
            if paso == "tomas":
                asyncio.run(tomas(cual))
            elif paso == "publicar":
                publicar(cual, reemplazar="--reemplazar" in sys.argv)
            elif paso == "armar":
                armar(cual, igual="--igual" in sys.argv)
    print("listo en", round(time.time() - t0), "s", flush=True)
