"""S1 de la Spec-830, la voz: una oración por segmento en audiogen.

Pide a audiogen (dev, :8050) el intro y el outro de «El monte prohibido» con `[voice=calabaza]`:
  - `oraciones`: una oración por línea (un segmento cada una), dos corridas para ver si la
    misma oración da el mismo audio;
  - `bloque`: todo el texto en una sola línea, para comparar si las oraciones sueltas
    suenan cortadas.
Guarda los WAV de cada segmento y el master, y escribe `salidas/s1/informe.json` con los
tiempos de cada oración y cuánto se parecen las dos corridas.

    uv run python scripts/research/830/s1_voz.py
"""

import json
import re
import shutil
import sqlite3
import time
import wave
from array import array
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).resolve().parent
SAL = AQUI / "salidas/s1"
API = "http://localhost:8050/api/v1"
AUDIOGEN = Path("/home/rick/LLM/apps/audiogen")
NARRATIVA = "cc7469bb-69ed-49cd-880e-17fd8c29c9e0"  # El monte prohibido (dev)
CABECERA = "[motor=qwen3]\n[voice=calabaza]\n"

# Corta después de . ! ? (no de «...») seguido de espacio y mayúscula.
_CORTE = re.compile(r"(?<=[^.][.!?])\s+(?=[¿¡A-ZÁÉÍÓÚÑ])")


def oraciones(texto: str) -> list[str]:
    return [o.strip() for o in _CORTE.split(texto.strip()) if o.strip()]


def textos() -> dict[str, str]:
    c = sqlite3.connect(RAIZ / "data/dev/stories.db")
    (data,) = c.execute("select data from video_script where narrative_id=?", (NARRATIVA,)).fetchone()
    cal = json.loads(data)["calabaza"]
    return {"intro": cal["intro"], "outro": cal["outro"]}


def correr(md: str, nombre: str) -> Path:
    r = httpx.post(f"{API}/jobs", json={"markdown_content": md, "project_name": nombre}, timeout=30)
    r.raise_for_status()
    job = r.json()["id"]
    while True:
        j = httpx.get(f"{API}/jobs/{job}", timeout=30).json()
        if j["status"] in ("completed", "done", "failed", "error"):
            break
        time.sleep(3)
    if j.get("failed_segments") or j["status"] in ("failed", "error"):
        raise RuntimeError(f"{nombre}: {j}")
    salida = Path(j["output_path"])
    if not salida.is_absolute() or not salida.exists():  # ruta del contenedor (/app/output/…)
        salida = AUDIOGEN / "output" / Path(*salida.parts[salida.parts.index("output") + 1 :])
    return salida if salida.is_dir() else salida.parent


def textos_de(carpeta: Path) -> list[str]:
    """El texto (recortado) de cada segmento, como lo cortó audiogen (pysbd)."""
    out = []
    for linea in (carpeta / "job_metrics.jsonl").read_text().splitlines():
        e = json.loads(linea)
        if e["event"] == "segment.generate.start":
            out.append(e["data"]["text_preview"])
    return out


def leer(ruta: Path) -> tuple[array, int]:
    with wave.open(str(ruta)) as w:
        assert w.getsampwidth() == 2, ruta
        a = array("h", w.readframes(w.getnframes()))
        return a, w.getframerate()


def parecido(a: array, b: array) -> dict:
    n = min(len(a), len(b))
    if n == 0:
        return {"iguales": False}
    dif = max(abs(a[i] - b[i]) for i in range(n))
    sa = sum(x * x for x in a[:n]) ** 0.5
    sb = sum(x * x for x in b[:n]) ** 0.5
    prod = sum(a[i] * b[i] for i in range(n))
    return {
        "iguales": a == b,
        "largo_a_s": len(a),
        "largo_b_s": len(b),
        "dif_max": dif,
        "correlacion": round(prod / (sa * sb), 4) if sa and sb else None,
    }


def main():
    SAL.mkdir(parents=True, exist_ok=True)
    informe = {}
    for cual, texto in textos().items():
        ors = oraciones(texto)
        md_or = CABECERA + "\n".join(ors) + "\n"
        md_bl = CABECERA + " ".join(ors) + "\n"
        corridas = {}
        for etiqueta, md in (("oraciones_1", md_or), ("oraciones_2", md_or), ("bloque", md_bl)):
            dest = SAL / cual / etiqueta
            if not (dest / "master.wav").exists():
                t0 = time.time()
                src = correr(md, f"s830_{cual}_{etiqueta}")
                shutil.copytree(src, dest, dirs_exist_ok=True)
                (dest / "segundos.txt").write_text(f"{time.time() - t0:.1f}\n")
                print(cual, etiqueta, "listo", flush=True)
            corridas[etiqueta] = dest
        segs = sorted((corridas["oraciones_1"] / "segments").glob("*.wav"))
        segs2 = sorted((corridas["oraciones_2"] / "segments").glob("*.wav"))
        segsb = sorted((corridas["bloque"] / "segments").glob("*.wav"))
        textos_seg = textos_de(corridas["oraciones_1"])
        filas, t = [], 0.0
        for i, (s1, s2, sb) in enumerate(zip(segs, segs2, segsb)):
            a, sr = leer(s1)
            b, _ = leer(s2)
            c, _ = leer(sb)
            dur = len(a) / sr
            filas.append(
                {
                    "oracion": textos_seg[i],
                    "desde": round(t, 2),
                    "dura": round(dur, 2),
                    "corrida_2": parecido(a, b),
                    "bloque": parecido(a, c),
                }
            )
            t += dur
        master, sr = leer(corridas["oraciones_1"] / "master.wav")
        bloque, srb = leer(corridas["bloque"] / "master.wav")
        informe[cual] = {
            "oraciones_mias": len(ors),
            "segmentos": len(segs),
            "suma_segmentos_s": round(t, 2),
            "master_s": round(len(master) / sr, 2),
            "bloque_s": round(len(bloque) / srb, 2),
            "filas": filas,
        }
    (SAL / "informe.json").write_text(json.dumps(informe, ensure_ascii=False, indent=2))
    print(json.dumps({k: {x: v[x] for x in v if x != "filas"} for k, v in informe.items()}, indent=2))
    for k, v in informe.items():
        for f in v["filas"]:
            c2, bl = f["corrida_2"], f["bloque"]
            print(k, f["desde"], f["dura"], c2["iguales"], c2.get("correlacion"), bl["iguales"], f["oracion"][:45])


if __name__ == "__main__":
    main()
