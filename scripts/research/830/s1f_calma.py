"""S1f: la familia pidió que no abra tanto la boca y que se mueva menos (se le ve el cuello) (2026-12-05).

Cambia solo el prompt (uno calmo) sobre las tomas 1 (plano medio, donde se ve el cuello) y 2 (primer plano):
- calma:       prompt calmo + el sampler oficial (contra el intro de s1e, solo cambia el prompt).
- calma_euler: prompt calmo + el sampler de antes (euler), que abría menos la boca.
Semilla 11, 416 × 224, mismas guías. Se monta con la voz 0,12 s antes.
Uso: uv run python scripts/research/830/s1f_calma.py
"""
import asyncio
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
AQUI = Path(__file__).parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "scripts/research/810"), str(AQUI)]
import arnes as A  # noqa: E402
import v2_ltx as V2  # noqa: E402
from s0v_video import PLANOS  # noqa: E402
from s1b_guia import ANTES, dura, ff  # noqa: E402

S = AQUI / "salidas/s0v"
OUT = AQUI / "salidas/s1f"
SEMILLA = 11
TOMAS = [1, 2]
PROMPT = (
    "A live-action horror host with a carved orange pumpkin head, glowing violet eyes and black "
    "headphones talks calmly to the camera into his handheld microphone inside a candle-lit crypt. "
    "He speaks in a low, slow whisper: his carved mouth moves with the words in small, subtle movements, "
    "opening only slightly and closing again. His head and body stay almost completely still; he does not "
    "nod, turn or lean. Candles flicker in the background. Static camera, cinematic, sharp focus on the face."
)
EXTRA = {
    "medio": " His hands stay still, holding the microphone.",
    "cerca": " Close-up of his face.",
    "lado": " Seen from the side, he stays still.",
}
NEUTRO = (
    "A live-action horror host with a carved orange pumpkin head, glowing violet eyes and black "
    "headphones talks to the camera into his handheld microphone inside a candle-lit crypt. "
    "Candles flicker in the background. Static camera, cinematic."
)
VARIANTES = {
    "calma": {"sampler_1": "euler_ancestral_cfg_pp", "sampler_2": "euler_cfg_pp"},
    "calma_euler": {},
    # sin decirle nada de la boca ni del cuerpo: qué hace LTX solo con el audio
    "neutro": {"sampler_1": "euler_ancestral_cfg_pp", "sampler_2": "euler_cfg_pp", "prompt": NEUTRO},
}


def montar(toma: Path, i: int, destino: Path) -> None:
    voz = S / f"voz_{i}.wav"
    ff("-i", toma, "-i", voz, "-map", "0:v", "-map", "1:a", "-t", dura(voz),
       "-vf", "scale=1280:-2:flags=lanczos,fps=24", "-af", f"atrim=start={ANTES},asetpts=PTS-STARTPTS,apad",
       "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", destino)


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    c = A.ClienteVideo()
    await c.liberar()
    for i in TOMAS:
        plano = PLANOS[i - 1]
        s = dura(S / f"voz_{i}.wav")
        for nombre, extra in VARIANTES.items():
            toma = OUT / f"toma{i}_{nombre}_crudo.mp4"
            if toma.exists():
                continue
            r = await c.clip("ltx", {"prompt": extra.get("prompt", PROMPT) + ("" if "prompt" in extra else EXTRA[plano]), "segundos": round(s, 3), "ancho_1": 416,
                                     "alto_1": 224, "cuadros": V2.cuadros_ltx(s), "semilla": SEMILLA,
                                     "prefijo": f"spec830/s1f_{i}_{nombre}",
                                     **{k: v for k, v in extra.items() if k != "prompt"}},
                             {"imagen": S / f"plano_{plano}.png", "audio": S / f"guia_{i}.wav"}, toma)
            print(i, nombre, r, flush=True)
    await c.liberar()
    for i in TOMAS:
        montar(AQUI / f"salidas/s1e/toma_{i}.mp4", i, OUT / f"toma{i}_antes.mp4")
        for nombre in VARIANTES:
            montar(OUT / f"toma{i}_{nombre}_crudo.mp4", i, OUT / f"toma{i}_{nombre}.mp4")
    print("FIN", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
