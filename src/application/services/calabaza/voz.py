"""La voz de la Calabaza (Spec-830 C1): una oración por pedido a audiogen, cada WAV guardado
por el hash de su texto, y la voz entera armada en Python (0,3 s entre oraciones)."""

import re
from pathlib import Path

from src.application.services.calabaza.audio import duracion_wav, hash_archivo, unir_wav
from src.application.services.calabaza.config import Config
from src.application.services.calabaza.estado import Estado, Oracion, huella
from src.infrastructure.adapters.audiogen.client import AudiogenPort

# Corta después de . ! ? (no en «...») cuando sigue una mayúscula o un signo de apertura.
_CORTE = re.compile(r"(?<=[^.][.!?])\s+(?=[¿¡«\"A-ZÁÉÍÓÚÑ])")


def oraciones(texto: str) -> list[str]:
    return [o.strip() for o in _CORTE.split(" ".join(texto.split())) if o.strip()]


def al_dia(estado: Estado, texto: str) -> bool:
    return bool(estado.voz) and estado.texto == texto.strip()


async def hacer(
    estado: Estado, texto: str, cual: str, carpeta: Path, cfg: Config, audiogen: AudiogenPort
) -> bool:
    """Deja la voz del texto en `estado` (pide solo las oraciones nuevas). True si pidió algo."""
    pidio = False
    nuevas = []
    for o in oraciones(texto):
        h = huella(o, cfg.voz.voz, cfg.voz.motor)
        archivo = f"voz/{h}.wav"
        ruta = carpeta / archivo
        if not ruta.exists():
            await audiogen.decir(o, cfg.voz.voz, cfg.voz.motor, ruta)
            pidio = True
        nuevas.append(Oracion(texto=o, hash=h, archivo=archivo, dura=round(duracion_wav(ruta), 3)))
    if not nuevas:
        raise ValueError("sin oraciones")
    estado.oraciones = nuevas
    estado.voz = "voz.wav"
    estado.voz_dura = round(
        unir_wav(
            [carpeta / o.archivo for o in nuevas],
            cfg.voz.pausa_s,
            cfg.voz.cola_s.get(cual, 0.5),
            carpeta / estado.voz,
        ),
        3,
    )
    estado.voz_hash = hash_archivo(carpeta / estado.voz)
    estado.texto = texto.strip()
    return pidio
