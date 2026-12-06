"""S1b-A: ¿la boca va atrasada? El mismo video con la voz corrida −120, 0 y +120 ms (sin GPU).

Corre solo el audio: el video no cambia. «Voz antes» = el audio arranca 120 ms antes que los
cuadros (le saca 120 ms al comienzo); «voz después» = le suma 120 ms de silencio al comienzo.
Uso: uv run python scripts/research/830/s1b_desfase.py
"""
import subprocess
from pathlib import Path

AQUI = Path(__file__).parent
S = AQUI / "salidas/s0v"
OUT = AQUI / "salidas/s1b"
CORRIMIENTOS = {"voz_antes": -0.12, "como_esta": 0.0, "voz_despues": 0.12}
FUENTES = {
    "intro": S / "intro_s11.mp4",
    "toma2": S / "parte_2_s11.mp4",  # primer plano de 8 s: donde más se ve la boca
}


def correr(fuente: Path, s: float, destino: Path) -> None:
    if s < 0:
        filtro = f"atrim=start={-s},asetpts=PTS-STARTPTS,apad"
    else:
        filtro = f"adelay={round(s * 1000)}:all=1,apad"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(fuente), "-map", "0:v", "-map", "0:a",
                    "-c:v", "copy", "-af", filtro, "-shortest", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(destino)], check=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for nombre, fuente in FUENTES.items():
        for etiqueta, s in CORRIMIENTOS.items():
            destino = OUT / f"{nombre}_{etiqueta}.mp4"
            correr(fuente, s, destino)
            print(destino.name)


if __name__ == "__main__":
    main()
