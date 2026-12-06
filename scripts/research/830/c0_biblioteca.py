"""C0 (Spec-830, construcción): la biblioteca aprobada en S4 pasa a `data/banco/calabaza/`.

Copia las poses de entrada de las tomas habladas (las de S3 v2, 832 × 448, sin «Divertido»: su boca es
una raya, ni «Costado»: D16), la cripta 22 y los ojos que se apagan, y escribe `banco.yaml` con la caja de
la cabeza de cada pose (fracciones del cuadro), que usa el chequeo de escala de las tomas.

    uv run --with numpy python scripts/research/830/c0_biblioteca.py
"""
import shutil
import sys
from pathlib import Path

import yaml

AQUI = Path(__file__).parent
RAIZ = AQUI.parents[2]
sys.path[:0] = [str(RAIZ), str(AQUI.parent / "810"), str(AQUI)]
import s3v2_reglas as R  # noqa: E402
import s4_biblioteca as B  # noqa: E402

DEST = RAIZ / "data/banco/calabaza"
POR_PLANO = {"medio": ["bienvenida", "quieto", "capa"], "cerca": ["senala", "bienvenida", "quieto", "capa"]}


def main() -> None:
    (DEST / "poses").mkdir(parents=True, exist_ok=True)
    eleccion = yaml.safe_load((AQUI / "s4_eleccion.yaml").read_text())
    poses = {}
    for plano, lista in POR_PLANO.items():
        for pose in lista:
            nombre = f"{pose}_{plano}.png"
            shutil.copy(R.entrada(pose, plano), DEST / "poses" / nombre)
            crudo = B.OUT / "poses" / f"{pose}_s{eleccion['poses'][pose]}_crudo.png"
            x0, y0, x1, y1 = B.cabeza_en_cuadro(crudo, plano)
            poses.setdefault(plano, []).append({
                "pose": pose, "archivo": f"poses/{nombre}",
                "cabeza": [round(x0 / B.W, 4), round(y0 / B.H, 4), round(x1 / B.W, 4), round(y1 / B.H, 4)],
            })
    shutil.copy(AQUI / "salidas/s0v" / f"{eleccion['cripta']}.png", DEST / "cripta.png")
    shutil.copy(AQUI / "salidas/s4/ojos_se_apagan.mp4", DEST / "ojos_se_apagan.mp4")
    ficha = {
        "version": 1,
        "nota": "Biblioteca de la Calabaza (Spec-830 §4.1), aprobada en el tablero de dev el 2026-12-05. "
                "La pose de entrada de una toma hablada tiene que tener la boca abierta (S3 v3).",
        "cripta": {"archivo": "cripta.png", "de": f"Z-Image, {eleccion['cripta']} (S4)", "aprobada": True},
        "ojos_se_apagan": {"archivo": "ojos_se_apagan.mp4", "de": "Python sobre la pose (S4, segunda vuelta)",
                           "aprobada": True},
        "poses": poses,
    }
    (DEST / "banco.yaml").write_text(yaml.safe_dump(ficha, allow_unicode=True, sort_keys=False))
    print(yaml.safe_dump(ficha, allow_unicode=True, sort_keys=False))


if __name__ == "__main__":
    main()
