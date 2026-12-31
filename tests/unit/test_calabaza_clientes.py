"""Spec-910 P4: los clientes del muñeco y de Whisper contra un servidor de verdad en localhost."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from src.infrastructure.adapters.muneco.client import MunecoClient, MunecoError
from src.infrastructure.adapters.whisper.client import WhisperClient, WhisperError


@pytest.fixture
def servidor():
    """Responde lo que diga `respuesta` y anota lo que le pidieron."""
    estado = {"respuesta": (200, b""), "pedidos": []}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            cuerpo = self.rfile.read(int(self.headers["Content-Length"] or 0))
            estado["pedidos"].append((self.path, cuerpo))
            codigo, datos = estado["respuesta"]
            self.send_response(codigo)
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

        def log_message(self, *_):
            pass

    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield estado, f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


async def test_la_guia_queda_en_su_archivo(servidor, tmp_path):
    estado, url = servidor
    estado["respuesta"] = (200, b"video")
    voz = tmp_path / "v.wav"
    voz.write_bytes(b"RIFF")
    ruta = await MunecoClient(url).guia({"dura": 2}, voz, 57, tmp_path / "guias" / "a.mp4")
    assert ruta.read_bytes() == b"video"
    camino, cuerpo = estado["pedidos"][0]
    assert camino == "/guia" and json.loads(cuerpo) == {
        "hojita": {"dura": 2}, "voz": "UklGRg==", "cuadros": 57,
    }  # fmt: skip


async def test_si_el_muneco_falla_no_queda_nada_a_medias(servidor, tmp_path):
    estado, url = servidor
    estado["respuesta"] = (500, b'{"error": "blender"}')
    voz = tmp_path / "v.wav"
    voz.write_bytes(b"RIFF")
    with pytest.raises(MunecoError) as e:
        await MunecoClient(url).guia({}, voz, 57, tmp_path / "a.mp4")
    assert "blender" in e.value.detalle and not (tmp_path / "a.mp4").exists()
    with pytest.raises(MunecoError, match="Avisale a tu papá"):
        await MunecoClient("http://127.0.0.1:9").guia({}, voz, 57, tmp_path / "a.mp4")


async def test_las_palabras_con_su_segundo(servidor, tmp_path):
    estado, url = servidor
    dichas = {"palabras": [{"w": "Buenas", "i": 0.1, "f": 0.5}, {"w": "noches.", "i": 0.5, "f": 1}]}
    estado["respuesta"] = (200, json.dumps(dichas).encode())
    audio = tmp_path / "o.wav"
    audio.write_bytes(b"RIFF")
    assert await WhisperClient(url).palabras(audio) == [("Buenas", 0.1, 0.5), ("noches.", 0.5, 1.0)]
    estado["respuesta"] = (200, b'{"otra": "cosa"}')
    with pytest.raises(WhisperError):
        await WhisperClient(url).palabras(audio)
    await WhisperClient("http://127.0.0.1:9").soltar()  # apagado: no importa
