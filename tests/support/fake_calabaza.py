"""Spec-830: un audiogen de mentira y una biblioteca chica de la Calabaza para los tests."""

import math
import struct
import wave
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

SR = 22050


def _wav(destino: Path, partes: list[tuple[float, bool]]) -> None:
    """Tramos de (segundos, suena): un tono o silencio, en 16 bits mono."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        for seg, suena in partes:
            n = int(seg * SR)
            w.writeframes(
                b"".join(
                    struct.pack(
                        "<h", int(8000 * math.sin(2 * math.pi * 220 * i / SR)) if suena else 0
                    )
                    for i in range(n)
                )
            )


class FakeAudiogen:
    """0,4 s por palabra. Una oración de más de 15 palabras lleva un silencio en el medio."""

    def __init__(self, caida: bool = False):
        self.pedidos: list[str] = []
        self.caida = caida
        self.por_archivo: dict[str, str] = {}

    async def decir(self, texto: str, voz: str, motor: str, destino: Path) -> Path:
        from src.infrastructure.adapters.audiogen.client import AudiogenError

        if self.caida:
            raise AudiogenError("La compu de la voz no está lista. Avisale a tu papá.")
        self.pedidos.append(texto)
        self.por_archivo[destino.name] = texto
        seg = 0.4 * len(texto.split())
        if len(texto.split()) > 15:
            _wav(destino, [(seg / 2, True), (0.4, False), (seg / 2, True)])
        else:
            _wav(destino, [(seg, True)])
        return destino


class FakeWhisper:
    """Las palabras de la oración, una cada 0,4 s, como las «dice» FakeAudiogen."""

    def __init__(self, audiogen: FakeAudiogen, caido: bool = False):
        self.audiogen = audiogen
        self.caido = caido
        self.pedidos = 0

    async def palabras(self, audio: Path) -> list[tuple[str, float, float]]:
        from src.infrastructure.adapters.whisper.client import WhisperError
        from src.messages import message

        if self.caido:
            raise WhisperError(message("calabaza.sin_whisper"))
        self.pedidos += 1
        texto = self.audiogen.por_archivo[audio.name]
        return [
            (p, round(0.4 * i, 2), round(0.4 * i + 0.4, 2)) for i, p in enumerate(texto.split())
        ]

    async def soltar(self) -> None:
        pass


class FakeMuneco:
    """Un muñeco de mentira: anota la hojita y devuelve un archivo cualquiera."""

    def __init__(self, caido: bool = False):
        self.caido = caido
        self.hojitas: list[dict] = []

    async def guia(self, hojita: dict, voz: Path, cuadros: int, destino: Path) -> Path:
        from src.infrastructure.adapters.muneco.client import MunecoError
        from src.messages import message

        if self.caido:
            raise MunecoError(message("calabaza.sin_muneco"))
        assert voz.exists() and (cuadros - 1) % 8 == 0
        self.hojitas.append(hojita)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(b"guia")
        return destino


def biblioteca(carpeta: Path) -> Path:
    """`banco/calabaza/` con poses chicas (una cabeza naranja sobre gris), la cripta y los ojos."""
    import subprocess

    base = carpeta / "calabaza"
    (base / "poses").mkdir(parents=True, exist_ok=True)
    poses: dict[str, list[dict]] = {}
    for plano, nombres in {
        "medio": ["bienvenida", "quieto", "capa"],
        "cerca": ["senala", "quieto"],
    }.items():
        for nombre in nombres:
            im = Image.new("RGB", (832, 448), (60, 60, 70))
            caja = (0.42, 0.1, 0.58, 0.4) if plano == "medio" else (0.38, 0.08, 0.62, 0.54)
            ImageDraw.Draw(im).ellipse(
                [caja[0] * 832, caja[1] * 448, caja[2] * 832, caja[3] * 448], fill=(230, 120, 20)
            )
            archivo = f"poses/{nombre}_{plano}.png"
            im.save(base / archivo)
            poses.setdefault(plano, []).append(
                {"pose": nombre, "archivo": archivo, "cabeza": list(caja)}
            )
    Image.new("RGB", (1664, 896), (30, 25, 35)).save(base / "cripta.png")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=832x448:d=1:r=24",
         "-pix_fmt", "yuv420p", str(base / "ojos_se_apagan.mp4")],
        check=True,
    )  # fmt: skip
    (base / "banco.yaml").write_text(
        yaml.safe_dump(
            {
                "cripta": {"archivo": "cripta.png"},
                "ojos_se_apagan": {"archivo": "ojos_se_apagan.mp4"},
                "poses": poses,
            }
        )
    )
    return carpeta
