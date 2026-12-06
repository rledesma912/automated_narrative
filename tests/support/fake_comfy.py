"""Un ComfyUI de mentira para los tests de las miniaturas (Spec-790): sin GPU ni red.

- `boceto_a_imagen` y `foto_img2img` devuelven la entrada (a ~1392 × 752 si es un boceto);
- `recortar` devuelve una máscara con una elipse blanca al centro (la «figura» o lo importante).
"""

from pathlib import Path

from PIL import Image, ImageDraw


class FakeComfy:
    def __init__(self, vram: float = 12000):
        self.vram = vram
        self.llamadas: list[str] = []

    async def vram_libre_mb(self) -> float:
        if self.vram <= 0:
            raise ConnectionError("apagada")
        return self.vram

    async def liberar(self) -> None:
        self.llamadas.append("liberar")

    async def correr(
        self, receta: str, valores: dict, entradas: dict[str, Path], destino: Path
    ) -> Path:
        self.llamadas.append(receta)
        destino.parent.mkdir(parents=True, exist_ok=True)
        entrada = Image.open(next(iter(entradas.values()))).convert("RGB")
        if receta == "recortar":
            m = Image.new("L", entrada.size, 0)
            w, h = entrada.size
            ImageDraw.Draw(m).ellipse((w * 0.35, h * 0.05, w * 0.65, h * 0.98), fill=255)
            m.save(destino)
        else:
            entrada.save(destino)
        return destino

    # ── Spec-830: el video de la Calabaza ───────────────────────────────────────
    se_acercan: set[int] = set()  # semillas cuya toma «se acerca» (la cabeza crece)

    async def correr_video(
        self, receta: str, valores: dict, entradas: dict[str, Path], destino: Path, carpeta: Path
    ) -> Path:
        """Un video de 832 × 448 con la imagen de entrada (y, si la semilla está en
        `se_acercan`, la segunda mitad acercada al doble), del largo que pide LTX."""
        import subprocess
        import tempfile

        self.llamadas.append(f"{receta}:{valores['semilla']}")
        assert (carpeta / receta / "workflow.api.json").exists()
        assert set(entradas) == {"imagen", "audio"}
        destino.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(entradas["imagen"]).convert("RGB").resize((832, 448))
        segundos = valores["cuadros"] / 24
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / "a.png"
            im.save(a)
            b = Path(tmp) / "b.png"
            if valores["semilla"] in self.se_acercan:
                w, h = im.size
                im.crop((w // 4, 0, w * 3 // 4, h // 2)).resize((w, h)).save(b)
            else:
                im.save(b)
            mitad = f"{segundos / 2:.3f}"
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", mitad, "-i", str(a),
                 "-loop", "1", "-t", mitad, "-i", str(b),
                 "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]",
                 "-r", "24", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast",
                 str(destino)],
                check=True,
            )  # fmt: skip
        return destino
