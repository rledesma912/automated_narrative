"""S3c: la compuerta del audio (AudioTimestepOverride) contra S3 v2, una sola cosa cambiada (2026-12-05).

Mismo tramo, misma pose, mismo prompt y **misma semilla** que la toma A de S3 v2; lo único distinto es la
receta `ltx_boca` (el nodo 39 entre la LoRA y los guías, escala 0,93). Tramos: los tres que no pasaron
ni con 4 intentos (intro 2 y 3, outro 11) y dos de plano medio (intro 1, outro 3).
Salida: cada par lado a lado (S3 v2 | con la compuerta) con la voz, y la medición de las dos.

    set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 \\
    uv run --with numpy python scripts/research/830/s3c_compuerta.py [escala]
"""
import asyncio
import json
import sys
from pathlib import Path

AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI.parents[2]), str(AQUI.parent / "810"), str(AQUI)]
import arnes as A  # noqa: E402
import s3v2_reglas as R  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s1b_guia import ff  # noqa: E402
from s1i_boca_media import PROMPT  # noqa: E402

OUT = AQUI / "salidas/s3c"
TRAMOS = [("intro", 1), ("intro", 2), ("intro", 3), ("outro", 3), ("outro", 11)]


async def main(escala: float) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    c = A.ClienteVideo()
    await c.liberar()
    res = {}
    for cual, n in TRAMOS:
        t = next(x for x in R.plan(cual) if x["n"] == n)
        reg = json.loads((R.OUT / cual / "registro.json").read_text())[str(n)]
        semilla = reg["A"]
        antes = R.OUT / cual / "intentos" / f"toma_{n}_s{semilla}.mp4"
        guia = R.OUT / cual / "intentos" / f"guia_{n}.wav"
        toma = OUT / f"{cual}_{n}_compuerta_{escala}.mp4"
        if not toma.exists():
            r = await c.clip("ltx_boca", {"prompt": PROMPT + R.EXTRA[t["plano"]], "segundos": round(t["dura"], 3),
                                          "ancho_1": 416, "alto_1": 224, "cuadros": V2.cuadros_ltx(t["dura"]),
                                          "semilla": int(semilla), "escala_audio": escala,
                                          "prefijo": f"spec830/s3c_{cual}_{n}"},
                             {"imagen": R.entrada(t["pose"], t["plano"]), "audio": guia}, toma)
            print(cual, n, r, flush=True)
        res[f"{cual}_{n}"] = {"texto": t["texto"], "antes": reg["intentos"][semilla], "compuerta": R.medir(toma, t, guia)}
        # lado a lado, con la voz del tramo (sin comprimir: la del master)
        voz = R.OUT.parent / "s2d" / f"voz_{cual}" / "master.wav"
        ff("-i", antes, "-i", toma, "-ss", f"{t['desde']:.3f}", "-t", f"{t['dura']:.3f}", "-i", voz,
           "-filter_complex", "[0:v]scale=-2:540[a];[1:v]scale=-2:540[b];[a][b]hstack[v]",
           "-map", "[v]", "-map", "2:a", "-shortest", "-c:v", "libx264", "-crf", 20, "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", OUT / f"{cual}_{n}_comparar.mp4")
        print(cual, n, {k: res[f"{cual}_{n}"][k].get("boca_voz") for k in ("antes", "compuerta")}, flush=True)
    await c.liberar()
    (OUT / f"medicion_{escala}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main(float(sys.argv[1]) if len(sys.argv) > 1 else 0.93))
