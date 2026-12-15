# ruff: noqa: N803, N806  (spike: C y D son la carpeta de salida)
"""Spec-890 §9, ronda 9: la foto de la ronda 6 tal cual + la sombra de lo tapado, puesta DESPUÉS de la
foto (Python solo oscurece): la parte de la silueta que queda detrás de la tela (la misma máscara de la
ronda 6), difuminada, solo sobre la tela. La forma de la carpa la decide la foto, no la sombra."""

import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

sys.path.insert(0, str(Path(__file__).parent))
import c2_capas_klein  # noqa: E402
from h_storyboard import OUT, PROD  # noqa: E402
from que_tapa import mascara, zonas  # noqa: E402
from storyboard import silueta  # noqa: E402

TAM = (1280, 720)
FUERZA, BORRONEO = 0.55, 18


def main(ronda: str = "r9") -> None:
    C = OUT.parent / "juez" / ronda
    C.mkdir(parents=True, exist_ok=True)
    c2_capas_klein.C = C
    b = PROD / "bocetos"
    fig_b, esc_b = Image.open(b / "personaje.png"), Image.open(b / "escenario.png")
    et, _ = zonas(esc_b)
    zs = json.loads((OUT.parent / "juez" / "r3" / "zonas.json").read_text())
    delante = mascara(et, [z["numero"] for z in zs if z["delante"]], TAM)
    tapado = ImageChops.multiply(silueta(fig_b, TAM), delante)
    sombra = tapado.filter(ImageFilter.GaussianBlur(BORRONEO))
    sombra = ImageChops.multiply(
        sombra, delante.filter(ImageFilter.GaussianBlur(3))
    )  # solo en la tela
    sombra = sombra.point(lambda v: int(v * FUERZA))
    filas: list = []
    for s in (11, 23):
        foto = Image.open(OUT.parent / "juez" / "r6" / f"klein_s{s}.png").convert("RGB").resize(TAM)
        oscura = foto.point(lambda v: int(v * 0.25))
        p = C / f"klein_s{s}.png"
        Image.composite(oscura, foto, sombra).save(p)
        c2_capas_klein.medir("klein", s, p, 0, filas)


if __name__ == "__main__":
    main(*sys.argv[1:])
