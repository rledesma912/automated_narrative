"""S2d: el plan de tomas y el borrador con fotos, antes de gastar GPU (Spec-830 §3.1 [2] y [3]).

Con la voz `calabaza-grave` del intro y del outro de «El monte prohibido»:
- **El plan** (Python puro, una semilla por episodio): la voz en tramos (una oración por toma; si pasa de
  `TRAMO_MAX` s, se corta en el silencio más cercano al medio) y un plano por tramo con las reglas de abajo.
  Se guarda en `plan_<cual>.json`: lo que después escribe el FCPXML y lo que genera LTX.
- **El borrador** (ffmpeg, segundos): la cortina, el glitch y cada tramo con la foto de su plano, su número,
  qué plano es, cuánto dura y lo que dice, con la voz real. Para decidir el reparto antes de la GPU.
- **La línea de tiempo** en una imagen, para mirarla de un vistazo.

    uv run --with numpy python scripts/research/830/s2d_plan.py
"""
import json
import random
import sys
import textwrap
import time
import wave
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).parent
sys.path[:0] = [str(RAIZ), str(AQUI)]
import s2c_titulos as T  # noqa: E402
from s1_voz import AUDIOGEN, oraciones  # noqa: E402
from s1b_guia import dura, ff  # noqa: E402

OUT = AQUI / "salidas/s2d"
API = "http://localhost:8020/api/v1"  # audiogen producción (D15)
W, H, FPS, ANTES = 1920, 1080, 24, 0.12
FUENTE = RAIZ / "assets/fonts/AtkinsonHyperlegible-Regular.ttf"
FUENTE_B = RAIZ / "assets/fonts/AtkinsonHyperlegible-Bold.ttf"

# ── Las reglas (después: config/calabaza/plan.yaml) ─────────────────────────────
TRAMO_MAX = 6.0  # una toma más larga se aleja más (lo de la 810): se corta en un silencio
SILENCIO_MIN = 0.18  # un silencio de adentro de la oración que sirve para cortar
TOPE_MEDIO = 2  # el plano medio es el más caro y el que más se aleja
LADO_MIN = 2.5  # el de costado necesita tiempo para girar a cámara (D12)
LADO_CADA = 5  # como mucho un costado cada 5 tomas: es el que más falla y alternarlo cansa
NOMBRE = {"medio": "Plano medio", "cerca": "Primer plano", "lado": "De costado, gira a cámara"}
COLOR = {"medio": (120, 90, 200), "cerca": (220, 120, 40), "lado": (60, 150, 140), "cortina": (90, 90, 90)}


@dataclass
class Tramo:
    n: int
    desde: float  # en la voz (el master de audiogen)
    hasta: float
    plano: str
    texto: str

    @property
    def dura(self) -> float:
        return round(self.hasta - self.desde, 3)


# ── La voz ───────────────────────────────────────────────────────────────────
def pedir_voz(cual: str, texto: str) -> Path:
    destino = OUT / f"voz_{cual}"
    if (destino / "master.wav").exists():
        return destino
    if cual == "intro" and (AQUI / "salidas/s2b/voz/master.wav").exists():  # la de S2b, la misma
        import shutil

        shutil.copytree(AQUI / "salidas/s2b/voz", destino)
        return destino
    md = "[motor=qwen3]\n[voice=calabaza-grave]\n" + "\n".join(oraciones(texto)) + "\n"
    r = httpx.post(f"{API}/jobs", json={"markdown_content": md, "project_name": f"s830_plan_{cual}"}, timeout=30)
    r.raise_for_status()
    job = r.json()["id"]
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
    import shutil

    shutil.copytree(salida if salida.is_dir() else salida.parent, destino)
    return destino


def leer(wav: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(wav)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
        return a.reshape(-1, w.getnchannels()).mean(axis=1), w.getframerate()


def silencio_del_medio(wav: Path) -> float | None:
    """El centro del silencio de adentro de la oración más cercano al medio, en segundos."""
    a, sr = leer(wav)
    paso = int(sr * 0.02)
    e = np.array([np.sqrt(np.mean(a[i : i + paso] ** 2)) for i in range(0, len(a) - paso, paso)])
    umbral = max(e.max() * 0.06, 80)
    bajos = e < umbral
    huecos, i = [], 0
    while i < len(bajos):
        if bajos[i]:
            j = i
            while j < len(bajos) and bajos[j]:
                j += 1
            if (j - i) * 0.02 >= SILENCIO_MIN and i > 0 and j < len(bajos):  # ni el principio ni el final
                huecos.append((i + j) / 2 * 0.02)
            i = j
        else:
            i += 1
    medio = len(a) / sr / 2
    return min(huecos, key=lambda t: abs(t - medio)) if huecos else None


# ── El plan ──────────────────────────────────────────────────────────────────
def textos_completos(voz: Path, texto: str) -> list[str]:
    """audiogen guarda solo el principio de cada segmento: cada uno va de donde empieza su vista previa
    en el texto original hasta donde empieza la del siguiente."""
    previas = [json.loads(l)["data"]["text_preview"] for l in (voz / "job_metrics.jsonl").read_text().splitlines()
               if json.loads(l)["event"] == "segment.generate.start"]
    limpio = " ".join(texto.split())
    # Se compara sin espacios: audiogen escribe «presento ...» donde el texto dice «presento...».
    junto = "".join(limpio.split())
    pos = [i for i, c in enumerate(limpio) if not c.isspace()]  # de `junto` a `limpio`
    inicios, desde = [], 0
    for p in previas:
        j = junto.find("".join(p.split())[:16], desde)
        assert j >= 0, p
        inicios.append(pos[j])
        desde = j + 1
    return [limpio[a:b].strip() for a, b in zip(inicios, [*inicios[1:], len(limpio)])]


def tramos_de(voz: Path, texto: str, cola: float = 0.9) -> list[tuple[float, float, str]]:
    segs = sorted((voz / "segments").glob("*.wav"))
    textos = textos_completos(voz, texto)
    largos = [leer(s)[0].size / leer(s)[1] for s in segs]
    pausa = (dura(voz / "master.wav") - sum(largos)) / (len(largos) - 1)
    out, t = [], 0.0
    for i, (s, d, txt) in enumerate(zip(segs, largos, textos)):
        fin = t + d + (pausa if i < len(segs) - 1 else cola)
        corte = silencio_del_medio(s) if d > TRAMO_MAX else None
        if corte:
            a, b = partir_texto(txt, corte / d)
            out += [(t, t + corte, a), (t + corte, fin, b)]
        else:
            out.append((t, fin, txt))
        t += d + pausa
    return out


def partir_texto(txt: str, donde: float) -> tuple[str, str]:
    """El texto en dos, en la puntuación (coma, «...», dos puntos, punto y coma) más cercana a `donde`
    (0–1, la posición del silencio en la oración); sin puntuación, la palabra más cercana."""
    palabras = txt.split()
    largo = len(txt)
    pos, candidatos = 0, []
    for k, p in enumerate(palabras[:-1], start=1):
        pos += len(p) + 1
        pausa = p.endswith((",", "...", "…", ":", ";")) or palabras[k] in ("...", "…")
        candidatos.append((not pausa, abs(pos / largo - donde), k + (1 if palabras[k] in ("...", "…") else 0)))
    _, _, k = min(candidatos)
    return " ".join(palabras[:k]), " ".join(palabras[k:])


def planificar(tramos: list[tuple[float, float, str]], semilla: int) -> list[Tramo]:
    """Plano medio el primero; después primer plano o de costado, sin repetir, con el tope del medio."""
    rnd = random.Random(semilla)
    planos: list[str] = []
    for i, (desde, hasta, _) in enumerate(tramos):
        if i == 0:
            planos.append("medio")
            continue
        opciones = ["cerca", "cerca", "lado", "medio"]  # el primer plano, el más seguro, pesa doble
        if hasta - desde < LADO_MIN or "lado" in planos[-(LADO_CADA - 1):]:
            opciones = [o for o in opciones if o != "lado"]
        if planos.count("medio") >= TOPE_MEDIO:
            opciones = [o for o in opciones if o != "medio"]
        opciones = [o for o in opciones if o != planos[-1]] or ["cerca"]
        planos.append(rnd.choice(opciones))
    return [Tramo(i + 1, round(d, 3), round(h, 3), p, txt) for i, ((d, h, txt), p) in enumerate(zip(tramos, planos))]


# ── El borrador ──────────────────────────────────────────────────────────────
def foto(t: Tramo, total: int) -> Image.Image:
    base = Image.open(AQUI / f"salidas/s0v/plano_{t.plano}.png").convert("RGB")
    base = base.resize((W, round(base.height * W / base.width)), Image.LANCZOS)
    base = base.crop((0, (base.height - H) // 2, W, (base.height - H) // 2 + H)) if base.height >= H else base.resize((W, H))
    d = ImageDraw.Draw(base, "RGBA")
    f, fb = ImageFont.truetype(str(FUENTE), 34), ImageFont.truetype(str(FUENTE_B), 40)
    d.rectangle([0, 0, W, 78], fill=(0, 0, 0, 170))
    d.text((32, 16), f"Toma {t.n} de {total} · {NOMBRE[t.plano]} · {t.dura:.1f} s".replace(".", ","), font=fb,
           fill=(*COLOR[t.plano], 255))
    d.text((W - 420, 22), "BORRADOR · se genera", font=f, fill=(230, 230, 230, 255))
    lineas = textwrap.wrap(t.texto, 70)[:3]
    alto = 20 + 48 * len(lineas)
    d.rectangle([0, H - alto - 20, W, H], fill=(0, 0, 0, 170))
    for k, l in enumerate(lineas):
        d.text((W // 2, H - alto + k * 48), l, font=f, fill=(245, 240, 230, 255), anchor="mt")
    return base


def linea_de_tiempo(cual: str, cortina: float, tramos: list[Tramo], fin: float | None) -> Path:
    total = cortina + tramos[-1].hasta + (fin or 0)
    img = Image.new("RGB", (W, 240), (24, 22, 30))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(str(FUENTE_B), 26)
    x = lambda s: 30 + (W - 60) * s / total  # noqa: E731
    bloques = [("cortina", 0, cortina, "Cortina")] + [
        (t.plano, cortina + t.desde, cortina + t.hasta, f"{t.n}") for t in tramos]
    if fin:
        bloques.append(("cortina", cortina + tramos[-1].hasta, total, "Cierre"))
    for plano, a, b, txt in bloques:
        if b - a < 0.05:  # el outro no tiene cortina de entrada
            continue
        d.rectangle([x(a) + 1, 60, x(b) - 1, 150], fill=COLOR[plano])
        d.text(((x(a) + x(b)) / 2, 105), txt, font=f, fill=(255, 255, 255), anchor="mm")
    for s in range(0, int(total) + 1, 5):
        d.line([x(s), 155, x(s), 168], fill=(160, 160, 160))
        d.text((x(s), 172), f"{s} s", font=ImageFont.truetype(str(FUENTE), 20), fill=(160, 160, 160), anchor="mt")
    d.text((30, 14), f"{cual.capitalize()}: {total:.1f} s".replace(".", ","), font=f, fill=(240, 240, 240))
    lx = 420
    for p in ("medio", "cerca", "lado"):
        d.rectangle([lx, 18, lx + 22, 40], fill=COLOR[p])
        d.text((lx + 30, 14), NOMBRE[p], font=ImageFont.truetype(str(FUENTE), 24), fill=(220, 220, 220))
        lx += 60 + d.textlength(NOMBRE[p], font=ImageFont.truetype(str(FUENTE), 24))
    ruta = OUT / f"linea_{cual}.png"
    img.save(ruta)
    return ruta


def cortina_salida() -> list[Image.Image]:
    """El cierre: la cripta, el nombre del canal letra por letra y un fundido a negro (los ojos que se
    apagan son de la biblioteca, S4: todavía no están)."""
    viejo = T.TITULO, T.ARRIBA
    T.TITULO, T.ARRIBA = "La Calabaza de la Cripta", "Buenas noches"
    cuadros = [c for c, _ in T.cortina_cuadros()]
    T.TITULO, T.ARRIBA = viejo
    n = len(cuadros)
    return [Image.eval(c, lambda v, k=k: int(v * min(1, (n - k) / (FPS * 1.2)))) for k, c in enumerate(cuadros)]


def borrador(cual: str, voz: Path, tramos: list[Tramo]) -> Path:
    d = OUT / cual
    d.mkdir(exist_ok=True)
    piezas = []
    if cual == "intro":
        cortina = [c for c, _ in T.cortina_cuadros()]
        T.escribir(cortina, d / "cortina.mp4")
        primera = foto(tramos[0], len(tramos))
        T.escribir(T.glitch(cortina[-1], primera), d / "glitch.mp4")
        piezas += [d / "cortina.mp4", d / "glitch.mp4"]
    antes = sum(dura(p) for p in piezas)
    for t in tramos:
        png = d / f"tramo_{t.n}.png"
        foto(t, len(tramos)).save(png)
        mp4 = d / f"tramo_{t.n}.mp4"
        ff("-loop", 1, "-i", png, "-t", f"{t.dura:.3f}", "-r", FPS, "-vf", "format=yuv420p",
           "-c:v", "libx264", "-crf", 20, "-tune", "stillimage", mp4)
        piezas.append(mp4)
    fin = 0.0
    if cual == "outro":
        cierre = cortina_salida()
        T.escribir(cierre, d / "cierre.mp4")
        piezas.append(d / "cierre.mp4")
        fin = len(cierre) / FPS
    lista = d / "lista.txt"
    lista.write_text("".join(f"file '{p.resolve()}'\n" for p in piezas))
    ms = int(antes * 1000)
    total = sum(dura(p) for p in piezas)
    salida = OUT / f"borrador_{cual}.mp4"
    ff("-f", "concat", "-safe", 0, "-i", lista, "-i", voz / "master.wav",
       "-filter_complex", f"[1:a]atrim=start={ANTES},asetpts=PTS-STARTPTS,adelay={ms}|{ms},apad=whole_dur={total:.3f}[a]",
       "-map", "0:v", "-map", "[a]", "-t", f"{total:.3f}", "-c:v", "libx264", "-crf", 23, "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", salida)
    linea_de_tiempo(cual, antes, tramos, fin)
    return salida


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    textos = T_textos()
    resumen = {}
    for cual, semilla in (("intro", 830), ("outro", 831)):
        voz = pedir_voz(cual, textos[cual])
        tramos = planificar(tramos_de(voz, textos[cual], cola=0.9 if cual == "intro" else 0.4), semilla)
        (OUT / f"plan_{cual}.json").write_text(json.dumps([asdict(t) | {"dura": t.dura} for t in tramos],
                                                          ensure_ascii=False, indent=1))
        mp4 = borrador(cual, voz, tramos)
        resumen[cual] = {"tramos": len(tramos), "planos": [t.plano for t in tramos],
                         "largos": [t.dura for t in tramos], "borrador_s": round(dura(mp4), 2)}
    print(json.dumps(resumen, ensure_ascii=False, indent=1))


def T_textos() -> dict[str, str]:
    from s1_voz import textos

    return textos()


if __name__ == "__main__":
    main()
