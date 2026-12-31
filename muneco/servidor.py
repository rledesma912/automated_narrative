"""El muñeco de la Calabaza (Spec-910 P4): un servicio chico en la PC, como ComfyUI y audiogen.

Recibe la hojita de una toma y su voz, corre Blender sin abrirlo y devuelve la guía que copia LTX.
Solo biblioteca estándar: necesita `blender` y `ffmpeg`.

GET  /salud  → {"ok": true, "version": …, "ocupado": …}
POST /guia   → {"hojita": {…}, "voz": <WAV en base64>, "cuadros": 8k+1} → video/mp4
"""

import base64
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
VERSION = 1
HOST = os.environ.get("MUNECO_HOST", "127.0.0.1")
PUERTO = int(os.environ.get("MUNECO_PUERTO", "8060"))
BLENDER = os.environ.get("BLENDER", "blender")
TOPE_BYTES = 20_000_000
TOPE_S = 15.0  # una toma más larga no es de este video
ESPERA_S = 600
UNO = threading.Lock()  # un Blender a la vez: comparte la placa con ComfyUI


class PedidoError(ValueError):
    """Un pedido que no se puede hacer (400)."""


def revisar(pedido: dict) -> tuple[dict, bytes, int]:
    try:
        h, voz, cuadros = pedido["hojita"], base64.b64decode(pedido["voz"]), int(pedido["cuadros"])
        dura = float(h["dura"])
        plano = h["pose"].rsplit("_", 1)[1]
        pedidos = {i["brazo"] for i in h["indicaciones"] if "brazo" in i}
        faltan = pedidos - set(h["gestos"])
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as e:
        raise PedidoError(f"hojita incompleta: {e!r}") from None
    if not 0 < dura <= TOPE_S or not math.isfinite(dura):
        raise PedidoError(f"dura {dura}")
    if plano not in ("cerca", "medio") or faltan or not h["indicaciones"]:
        raise PedidoError(f"plano {plano}, gestos que faltan {sorted(faltan)}")
    if voz[:4] != b"RIFF" or not 1 <= cuadros <= 24 * TOPE_S + 17:
        raise PedidoError("la voz no es un WAV o sobran cuadros")
    limpia = {k: h[k] for k in ("dura", "pose", "indicaciones", "gestos")}
    return limpia | {"articula": bool(h.get("articula"))}, voz, cuadros


def correr(*a: object) -> None:
    p = subprocess.run([str(x) for x in a], capture_output=True, text=True, timeout=ESPERA_S)
    if p.returncode:
        raise RuntimeError((p.stdout + p.stderr)[-1500:])


def comando_video(carpeta: Path, medio: bool, cuadros: int, destino: Path) -> list:
    """Los PNG de profundidad en un video de 8k + 1 cuadros (el último se repite)."""
    cola = "tpad=stop=16:stop_mode=clone"
    entrada = ["ffmpeg", "-v", "error", "-y", "-framerate", 24, "-i", carpeta / "d_%04d.png"]
    if medio:
        # Donde no hay nadie, la forma del pasillo: con el fondo liso, LTX mueve la cámara.
        entrada += ["-loop", 1, "-framerate", 24, "-i", AQUI / "cripta_medio.png", "-filter_complex",
                    "[0:v]format=gray,split[a][b];[b]lutyuv=y='if(lte(val,22),255,0)'[m];"
                    f"[1:v]format=gray[c];[a][c][m]maskedmerge,{cola}"]  # fmt: skip
    else:
        entrada += ["-vf", cola]
    return [
        *entrada,
        "-frames:v",
        cuadros,
        "-c:v",
        "libx264",
        "-crf",
        8,
        "-pix_fmt",
        "yuv420p",
        destino,
    ]


def guia(hojita: dict, voz: bytes, cuadros: int) -> bytes:
    with UNO, tempfile.TemporaryDirectory(prefix="muneco_") as tmp:
        d = Path(tmp)
        (d / "voz.wav").write_bytes(voz)
        hojita = hojita | {"voz": str(d / "voz.wav"), "salida": str(d)}
        (d / "toma.json").write_text(json.dumps(hojita))
        correr(BLENDER, "-b", "--factory-startup", "--python-exit-code", 1, "--python",
               AQUI / "calabaza3d.py", "--", d / "toma.json")  # fmt: skip
        correr(*comando_video(d, hojita["pose"].endswith("_medio"), cuadros, d / "guia.mp4"))
        return (d / "guia.mp4").read_bytes()


class Pedidos(BaseHTTPRequestHandler):
    def _json(self, codigo: int, cuerpo: dict) -> None:
        self._enviar(codigo, "application/json", json.dumps(cuerpo).encode())

    def _enviar(self, codigo: int, tipo: str, cuerpo: bytes) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self) -> None:  # noqa: N802
        if self.path != "/salud":
            return self._json(404, {"error": "no existe"})
        listo = bool(shutil.which(BLENDER) and shutil.which("ffmpeg"))
        self._json(
            200 if listo else 503, {"ok": listo, "version": VERSION, "ocupado": UNO.locked()}
        )

    def do_POST(self) -> None:  # noqa: N802
        largo = int(self.headers.get("Content-Length") or 0)
        if self.path != "/guia":
            return self._json(404, {"error": "no existe"})
        if not 0 < largo <= TOPE_BYTES:
            return self._json(413, {"error": "el pedido está vacío o es muy grande"})
        try:
            pedido = json.loads(self.rfile.read(largo))
            self._enviar(200, "video/mp4", guia(*revisar(pedido)))
        except (PedidoError, json.JSONDecodeError) as e:
            self._json(400, {"error": str(e)})
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
            self._json(500, {"error": str(e)[-1500:]})


if __name__ == "__main__":
    ThreadingHTTPServer((HOST, PUERTO), Pedidos).serve_forever()
