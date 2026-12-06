"""S3b: cuánto mueve la boca cada toma de S3 (2026-12-05: «en varios cortes la calabaza no mueve la boca»).

La caja de la cabeza sale de la pose sobre fondo gris (`s4.cabeza_en_cuadro`): en la cripta las velas
también son naranjas. Mide, con el chequeo de la 810: cuánto se mueve la boca cuando hay voz
(`boca_mueve`, mínimo 0,004), si sigue a la voz (`boca_voz`, mínimo 0,15) y cuánto cambia la parte de
arriba de la cabeza (`cabeza`, > 0,10 = se acerca o se va: el primerísimo primer plano).

    uv run --with numpy python scripts/research/830/s3b_medir_boca.py
"""
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image

AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI.parents[2]), str(AQUI.parent / "810"), str(AQUI)]
import arnes as A  # noqa: E402
import s3_punta_a_punta as S3  # noqa: E402
import s4_biblioteca as B  # noqa: E402

U = A.UMBRALES


def medir(toma: Path, pose: str, plano: str, guia: Path, semilla_pose: int) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        cs = [Image.open(c).convert("RGB") for c in A.cuadros_de(toma, Path(tmp))]
    k = cs[0].width / B.W
    x0, y0, x1, y1 = (v * k for v in B.cabeza_en_cuadro(B.OUT / "poses" / f"{pose}_s{semilla_pose}_crudo.png", plano))
    w, h = x1 - x0, y1 - y0
    arriba = tuple(int(v) for v in (x0, y0, x1, y0 + h / 2))
    boca = tuple(int(v) for v in (x0 + w / 6, y0 + h * 0.6, x1 - w / 6, y1))
    cab = max(A._dif(cs[0].crop(arriba), c.crop(arriba)) for c in cs)
    mov = [A._dif(cs[i - 1].crop(boca), cs[i].crop(boca)) for i in range(1, len(cs))]
    e = A.energia(A.muestras(guia), 1 / A.FPS)[1 : len(mov) + 1]
    con_voz = [m for m, en in zip(mov, e) if en > 0.02]
    r = {"boca_mueve": round(sum(con_voz) / max(1, len(con_voz)), 4), "boca_voz": round(A._pearson(mov, e), 3),
         "cabeza": round(cab, 3)}
    r["motivos"] = [m for m, malo in (("boca quieta", r["boca_mueve"] < U["boca_mueve_min"]),
                                      ("no sigue la voz", r["boca_voz"] < U["boca_voz_min"]),
                                      ("se acerca o se va", r["cabeza"] > U["cabeza_dif_max"])) if malo]
    return r


def main():
    el = S3.ELECCION["poses"]
    todo = {}
    for cual in ("intro", "outro"):
        d = S3.OUT / cual / "crudas"
        for t in S3.plan(cual):
            for letra in S3.SEMILLAS:
                r = medir(d / f"toma_{t['n']}{letra}.mp4", t["pose"], t["plano"], d / f"guia_{t['n']}.wav", el[t["pose"]])
                todo[f"{cual}_{t['n']}{letra}"] = {"plano": t["plano"], "pose": t["pose"], **r}
                print(cual, t["n"], letra, t["plano"], t["pose"], r, flush=True)
    (S3.OUT / "boca.json").write_text(json.dumps(todo, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
