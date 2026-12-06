"""Audio y video sin numpy (Spec-830): WAV con `wave`, el resto con ffmpeg."""

import array
import hashlib
import math
import subprocess
import wave
from pathlib import Path


def ff(*args: object) -> None:
    """ffmpeg callado; un error trae las últimas líneas."""
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *map(str, args)], capture_output=True, text=True
    )
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg: {r.stderr.strip()[-600:]}")


def duracion(ruta: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(r.stdout.strip())


def hash_archivo(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()[:16]


def leer_wav(ruta: Path) -> tuple[list[float], int]:
    """Las muestras en mono (promedio de los canales) y la frecuencia. Solo 16 bits."""
    with wave.open(str(ruta)) as w:
        canales, sr = w.getnchannels(), w.getframerate()
        if w.getsampwidth() != 2:
            raise ValueError(f"{ruta.name}: se espera PCM de 16 bits")
        datos = array.array("h", w.readframes(w.getnframes()))
    if canales == 1:
        return [float(v) for v in datos], sr
    return [sum(datos[i : i + canales]) / canales for i in range(0, len(datos), canales)], sr


def duracion_wav(ruta: Path) -> float:
    with wave.open(str(ruta)) as w:
        return w.getnframes() / w.getframerate()


def silencio_del_medio(ruta: Path, silencio_min_s: float, ventana_s: float = 0.02) -> float | None:
    """El centro del silencio de adentro (ni el principio ni el final) más cercano al medio,
    en segundos; None si no hay ninguno de al menos `silencio_min_s` (lo de S2d)."""
    muestras, sr = leer_wav(ruta)
    paso = max(1, int(sr * ventana_s))
    energia = [
        math.sqrt(sum(v * v for v in muestras[i : i + paso]) / paso)
        for i in range(0, len(muestras) - paso, paso)
    ]
    if not energia:
        return None
    umbral = max(max(energia) * 0.06, 80)
    huecos, i = [], 0
    while i < len(energia):
        if energia[i] < umbral:
            j = i
            while j < len(energia) and energia[j] < umbral:
                j += 1
            if (j - i) * ventana_s >= silencio_min_s and i > 0 and j < len(energia):
                huecos.append((i + j) / 2 * ventana_s)
            i = j
        else:
            i += 1
    medio = len(muestras) / sr / 2
    return min(huecos, key=lambda t: abs(t - medio)) if huecos else None


def unir_wav(partes: list[Path], pausa_s: float, cola_s: float, destino: Path) -> float:
    """Las oraciones una detrás de otra, con `pausa_s` entre cada una y `cola_s` al final,
    en el formato de la primera. Devuelve la duración."""
    with wave.open(str(partes[0])) as w:
        params = w.getparams()
    cuadro = params.nchannels * params.sampwidth
    silencio = lambda s: b"\0" * (int(round(s * params.framerate)) * cuadro)  # noqa: E731
    destino.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(destino), "wb") as out:
        out.setparams(params)
        for k, p in enumerate(partes):
            with wave.open(str(p)) as w:
                if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (
                    params.nchannels,
                    params.sampwidth,
                    params.framerate,
                ):
                    raise ValueError(f"{p.name}: otro formato de audio")
                out.writeframes(w.readframes(w.getnframes()))
            out.writeframes(silencio(pausa_s if k < len(partes) - 1 else cola_s))
    return duracion_wav(destino)
