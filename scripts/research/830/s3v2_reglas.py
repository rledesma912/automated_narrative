"""S3 v2: el punta a punta con las reglas D16–D19 (usuario, 2026-12-05, después de ver S3).

- **D16, sin costado:** los tramos de costado del plan de S2d pasan a primer plano.
- **D17, el texto primero:** el intro es la cortina con el título (más corta) → el glitch → la Calabaza ya
  hablando; sin los ojos que se encienden.
- **D18, sin primerísimo primer plano:** el prompt pide la cámara a la misma distancia; una toma en que la
  cabeza crece más de `ZOOM_MAX` no pasa.
- **D19, la boca se mide:** por tramo, hasta `INTENTOS` semillas; cada toma se mide (`s3b_medir_boca`) y
  se para cuando hay 2 que pasan. A = la mejor, B = la segunda (Lucas elige, D13).
- Sin «Secreto» ni «Pensativo» (el micrófono tapa la boca). Para no repetir pose en los primeros planos,
  las poses de plano medio se componen también en primer plano (sin GPU).

    set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 \\
    uv run --with numpy python scripts/research/830/s3v2_reglas.py poses|tomas|armar [intro|outro]
"""
import asyncio
import random
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI.parents[2]), str(AQUI.parent / "810"), str(AQUI)]
import arnes as A  # noqa: E402
import s2c_titulos as T  # noqa: E402
import s3_punta_a_punta as S3  # noqa: E402
import s3b_medir_boca as M  # noqa: E402
import s4_biblioteca as B  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s0v_video import FUERTE  # noqa: E402
from s1b_guia import ff  # noqa: E402
from s1i_boca_media import PROMPT  # noqa: E402

OUT = AQUI / "salidas/s3v2"
POSES = OUT / "poses"
SEMILLAS = [11, 23, 37, 53]  # hasta 4 intentos por tramo
INTENTOS = len(SEMILLAS)
ZOOM_MAX = 1.25  # la cabeza no puede crecer más que esto entre el primer y el último cuadro
DISTANCIA = " The camera stays at the same distance the whole time."
EXTRA = {
    "medio": " His hands stay still, holding the microphone." + DISTANCIA,
    "cerca": " Framed from the chest up." + DISTANCIA,
}
POR_PLANO = {
    "medio": ["bienvenida", "quieto", "capa", "divertido"],
    "cerca": ["senala", "bienvenida", "quieto", "divertido", "capa"],
}


def plan(cual: str) -> list[dict]:
    tramos = json.loads((S3.S2D / f"plan_{cual}.json").read_text())
    usadas = {p: 0 for p in POR_PLANO}
    for t in tramos:
        if t["plano"] == "lado":  # D16
            t["plano"] = "cerca"
        lista = POR_PLANO[t["plano"]]
        t["pose"] = lista[usadas[t["plano"]] % len(lista)]
        usadas[t["plano"]] += 1
    return tramos


def entrada(pose: str, plano: str) -> Path:
    return POSES / f"{pose}_{plano}_ltx.png"


def componer_poses() -> None:
    POSES.mkdir(parents=True, exist_ok=True)
    el = S3.ELECCION["poses"]
    for plano, lista in POR_PLANO.items():
        for pose in lista:
            p = B.OUT / "poses" / f"{pose}_s{el[pose]}"
            im = B.componer(Path(f"{p}_crudo.png"), Path(f"{p}_mascara.png"), plano, S3.CRIPTA)
            im.save(POSES / f"{pose}_{plano}.png")
            im.resize((832, 448), Image.Resampling.LANCZOS).save(entrada(pose, plano))


# ── medir ────────────────────────────────────────────────────────────────────
def escala(toma: Path, pose: str, plano: str) -> float:
    """Cuánto crece la cabeza (lo naranja cerca de ella) del primer al último cuadro."""
    with tempfile.TemporaryDirectory() as tmp:
        cs = A.cuadros_de(toma, Path(tmp))
        a, b = Image.open(cs[0]).convert("RGB"), Image.open(cs[-1]).convert("RGB")
    k = a.width / B.W
    x0, y0, x1, y1 = (v * k for v in B.cabeza_en_cuadro(B.OUT / "poses" / f"{pose}_s{S3.ELECCION['poses'][pose]}_crudo.png", plano))
    w, h = x1 - x0, y1 - y0
    caja = tuple(int(v) for v in (max(0, x0 - w * 0.5), max(0, y0 - h * 0.3), min(a.width, x1 + w * 0.5), min(a.height, y1 + h * 0.6)))

    def area(im):
        return sum(A.naranja(im.crop(caja)).histogram()[255:]) or 1

    return round(area(b) / area(a), 2)


def medir(toma: Path, t: dict, guia: Path) -> dict:
    r = M.medir(toma, t["pose"], t["plano"], guia, S3.ELECCION["poses"][t["pose"]])
    r["escala"] = escala(toma, t["pose"], t["plano"])
    r["pasa"] = (r["boca_voz"] >= A.UMBRALES["boca_voz_min"] and r["boca_mueve"] >= A.UMBRALES["boca_mueve_min"]
                 and r["escala"] <= ZOOM_MAX)
    return r


def elegir(d: Path, n: str, reg: dict) -> None:
    """A y B: primero las que pasan; si no alcanzan, las que no se corren ni se acercan; después por cómo
    sigue la boca a la voz."""
    orden = sorted(reg[n]["intentos"].items(),
                   key=lambda kv: (not kv[1]["pasa"], kv[1]["escala"] > ZOOM_MAX, -kv[1]["boca_voz"]))
    for letra, (semilla, _) in zip("AB", orden):
        shutil.copy(d / "intentos" / f"toma_{n}_s{semilla}.mp4", d / "crudas" / f"toma_{n}{letra}.mp4")
    shutil.copy(d / "intentos" / f"guia_{n}.wav", d / "crudas" / f"guia_{n}.wav")
    reg[n]["A"], reg[n]["B"] = orden[0][0], orden[1][0] if len(orden) > 1 else orden[0][0]


def reelegir(cual: str) -> None:
    d = OUT / cual
    reg = json.loads((d / "registro.json").read_text())
    for n in reg:
        elegir(d, n, reg)
    (d / "registro.json").write_text(json.dumps(reg, indent=1, ensure_ascii=False))


# ── las tomas ────────────────────────────────────────────────────────────────
async def tomas(cual: str) -> None:
    d = OUT / cual
    (d / "intentos").mkdir(parents=True, exist_ok=True)
    (d / "crudas").mkdir(exist_ok=True)
    voz = S3.S2D / f"voz_{cual}" / "master.wav"
    reg_p = d / "registro.json"
    reg = json.loads(reg_p.read_text()) if reg_p.exists() else {}
    c = A.ClienteVideo()
    await c.liberar()
    for t in plan(cual):
        s, n = t["dura"], str(t["n"])
        guia = d / "intentos" / f"guia_{n}.wav"
        if not guia.exists():
            ff("-ss", f"{t['desde']:.3f}", "-t", f"{s:.3f}", "-i", voz, "-af", f"apad,{FUERTE}",
               "-t", f"{s:.3f}", "-ac", 1, "-ar", A.SR, "-sample_fmt", "s16", guia)
        reg.setdefault(n, {"pose": t["pose"], "plano": t["plano"], "intentos": {}})
        for semilla in SEMILLAS:
            if sum(1 for v in reg[n]["intentos"].values() if v["pasa"]) >= 2:
                break
            if str(semilla) in reg[n]["intentos"]:
                continue
            toma = d / "intentos" / f"toma_{n}_s{semilla}.mp4"
            r = await c.clip("ltx", {"prompt": PROMPT + EXTRA[t["plano"]], "segundos": round(s, 3), "ancho_1": 416,
                                     "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": semilla,
                                     "prefijo": f"spec830/s3v2_{cual}_{n}_{semilla}"},
                             {"imagen": entrada(t["pose"], t["plano"]), "audio": guia}, toma)
            m = medir(toma, t, guia)
            reg[n]["intentos"][str(semilla)] = {"segundos_video": s, **r, **m}
            reg_p.write_text(json.dumps(reg, indent=1, ensure_ascii=False))
            print(cual, n, t["plano"], t["pose"], semilla, r["segundos"], m, flush=True)
        # A y B: primero las que pasan, después por cómo sigue la boca a la voz
        elegir(d, n, reg)
        reg_p.write_text(json.dumps(reg, indent=1, ensure_ascii=False))
    await c.liberar()


# ── armar: lo de S3 con el plan nuevo y el intro sin los ojos ─────────────────
def cortina_texto(d: Path, primera: Path) -> list[Path]:
    T.W, T.H = 1920, 1080
    T.fondo = lambda: Image.eval(Image.open(S3.CRIPTA).convert("RGB").resize((1920, 1080), Image.LANCZOS),
                                 lambda v: int(v * 0.7))
    T.TITULO = S3.TITULO
    # D17: el título y enseguida el glitch: 0,6 s para leerlo después de la última letra (S3: 1,4 s)
    cuadros = T.cortina_cuadros()
    rnd = random.Random(7)  # las mismas pausas que `cortina_cuadros`: cuándo cae la última letra
    escribir = 0.6 + sum(T.POR_LETRA * rnd.uniform(0.6, 1.5) for _ in T.TITULO)
    corte = min(len(cuadros), round((escribir + 0.6) * S3.FPS))
    cortina = [c for c, _ in cuadros[:corte]]
    T.escribir(cortina, d / "cortina.mp4")
    T.escribir([t for _, t in cuadros[:corte]], d / "titulo_alfa.mov", alfa=True)
    png = d / "primer_cuadro.png"
    ff("-i", primera, "-frames:v", 1, "-vf", "scale=-2:1080:flags=lanczos,crop=1920:1080", png)
    T.escribir(T.glitch(cortina[-1], Image.open(png).convert("RGB")), d / "glitch.mp4")
    return [d / "cortina.mp4", d / "glitch.mp4"]


def armar(cual: str) -> None:
    S3.OUT, S3.plan, S3.cortina_intro = OUT, plan, cortina_texto
    S3.armar(cual)


if __name__ == "__main__":
    paso, cuales = sys.argv[1], sys.argv[2:] or ["intro", "outro"]
    t0 = time.time()
    if paso == "poses":
        componer_poses()
        print([(c, [(t["n"], t["plano"], t["pose"]) for t in plan(c)]) for c in cuales])
    for cual in cuales:
        if paso == "tomas":
            asyncio.run(tomas(cual))
        elif paso == "armar":
            reelegir(cual)
            armar(cual)
    print("listo en", round(time.time() - t0), "s", flush=True)
