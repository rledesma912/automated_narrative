"""Un ComfyUI de mentira para los tests de las miniaturas (Spec-790): sin GPU ni red.

- `boceto_a_imagen` y `foto_img2img` devuelven la entrada (a ~1392 × 752 si es un boceto);
- `recortar` devuelve una máscara con una elipse blanca al centro (la «figura» o lo importante);
- `sam3_texto` (Spec-890) devuelve la cosa de `cosas` con ese nombre (una caja, la mitad derecha si
  no está) o una máscara vacía si el nombre está en `no_encuentra`;
- con «head:4» y «hand:6» (Spec-970, el control) devuelve una cabeza y dos manos, y una cabeza de
  más en las próximas `dos_cabezas` fotos;
- `klein_bocetos` y `qwen_mockup` devuelven su primera imagen, del tamaño de sus fotos.
"""

from pathlib import Path

from PIL import Image, ImageDraw


class FakeComfy:
    def __init__(self, vram: float = 12000):
        self.vram = vram
        self.llamadas: list[str] = []
        self.valores: list[dict] = []  # lo que recibió cada llamada (sin las entradas)
        self.cosas: dict[str, tuple[float, float, float, float]] = {}  # nombre → caja de 0 a 1
        self.no_encuentra: set[str] = set()
        self.dos_cabezas = 0  # en cuántas fotos «aparece» una segunda cabeza

    async def vram_libre_mb(self) -> float:
        if self.vram <= 0:
            raise ConnectionError("apagada")
        return self.vram

    async def liberar(self) -> None:
        self.llamadas.append("liberar")
        self.valores.append({})

    async def correr(
        self, receta: str, valores: dict, entradas: dict[str, Path], destino: Path
    ) -> Path:
        self.llamadas.append(receta)
        self.valores.append(dict(valores))
        destino.parent.mkdir(parents=True, exist_ok=True)
        entrada = Image.open(next(iter(entradas.values()))).convert("RGB")
        if receta == "sam3_texto":
            w, h = entrada.size
            m = Image.new("L", (w, h), 0)
            d = ImageDraw.Draw(m)
            if valores["texto"] == "hand:6":
                d.rectangle((w * 0.3, h * 0.6, w * 0.38, h * 0.7), fill=255)
                d.rectangle((w * 0.6, h * 0.6, w * 0.68, h * 0.7), fill=255)
            elif valores["texto"] == "head:4":
                d.rectangle((w * 0.4, h * 0.1, w * 0.55, h * 0.35), fill=255)
                foto = next(iter(entradas.values())).name.endswith("_prueba.png")
                if foto and self.dos_cabezas > 0:
                    self.dos_cabezas -= 1
                    d.rectangle((w * 0.7, h * 0.1, w * 0.85, h * 0.35), fill=255)
            elif valores["texto"] not in self.no_encuentra:
                x0, y0, x1, y1 = self.cosas.get(valores["texto"], (0.5, 0, 1, 1))
                d.rectangle((x0 * w, y0 * h, x1 * w - 1, y1 * h - 1), fill=255)
            m.save(destino)
        elif receta in ("klein_bocetos", "qwen_mockup"):
            entrada.resize((1344, 768)).save(destino)
        elif receta == "recortar":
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
        # Spec-910: con el banco de movimientos, además la guía del muñeco.
        guia = {"guia"} if receta == "ltx_guia" else set()
        assert set(entradas) == {"imagen", "audio"} | guia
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
