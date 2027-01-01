"""Spec-990: la copia de punta a punta, en un producción de mentira.

El script de la PC corre de verdad; lo único que se reemplaza es Docker: la orden que iría al
contenedor corre acá mismo, con las mismas rutas traducidas.
"""

import argparse
import asyncio
import contextlib
import errno
import importlib.util
import json
import shutil
import sqlite3
import sys
import tarfile
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from src.application.services.event_bus import GLOBAL_CHANNEL
from src.application.services.respaldo import aviso, paquete, restaurar
from src.cli import respaldo as cli
from src.config import settings
from src.infrastructure.database.connection import init_db
from src.main import app
from src.presentation.runtime import event_bus

_ruta = Path(__file__).resolve().parents[2] / "scripts" / "respaldo" / "respaldo.py"
_spec = importlib.util.spec_from_file_location("respaldo_pc", _ruta)
pc = importlib.util.module_from_spec(_spec)
sys.modules["respaldo_pc"] = pc
_spec.loader.exec_module(pc)
IMAGEN = pc.imagen
respaldo_router = importlib.import_module("src.presentation.routers.respaldo_router")


def _escribir(ruta: Path, texto: str = "x") -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto)


def _titulos(datos: Path) -> list[str]:
    with contextlib.closing(sqlite3.connect(datos / "stories.db")) as con:
        return [r[0] for r in con.execute("SELECT title FROM story ORDER BY title")]


def _sumar_historia(datos: Path, titulo: str) -> None:
    with contextlib.closing(sqlite3.connect(datos / "stories.db")) as con:
        con.execute("INSERT INTO story (id, title) VALUES (?, ?)", (titulo, titulo))
        con.commit()


@pytest.fixture
async def conf(tmp_path, monkeypatch):
    datos = tmp_path / "prod"
    datos.mkdir()
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{datos / 'stories.db'}")
    await init_db()
    mini = {
        "input": {"character_sketch": "bocetos/p.png"},
        "batches": [{"n": 1, "images": [{"template": "a", "file": "tanda_1/a.jpg"}]}],
    }
    _sumar_historia(datos, "h1")
    with contextlib.closing(sqlite3.connect(datos / "stories.db")) as con:
        con.execute(
            "INSERT INTO thumbnail (story_id, data, updated_at) VALUES ('h1', ?, '')",
            (json.dumps(mini),),
        )
        con.commit()
    _escribir(datos / "miniaturas/h1/bocetos/p.png")
    _escribir(datos / "miniaturas/h1/tanda_1/a.jpg")
    _escribir(datos / "miniaturas/h1/tanda_1/a_foto.png", "un paso intermedio")
    _escribir(datos / "backup_2026-01-01/stories.db", "vieja")
    _escribir(tmp_path / "banco/calabaza/cripta.png")
    _escribir(tmp_path / ".env.prod", "OPENAI_API_KEY=secreto-123\nENV=prod\n")
    c = pc.Conf(
        datos=datos,
        banco=tmp_path / "banco",
        destino=tmp_path / "cosas/respaldos",
        claves=tmp_path / ".env.prod",
    )
    (tmp_path / "cosas").mkdir()
    pc.preparar(c)

    def traducir(x: str) -> str:
        return x.replace("/app/data/prod", str(datos)).replace("/app/data/banco", str(c.banco))

    def imagen(_conf, *orden):
        p = argparse.ArgumentParser()
        cli.sumar(p.add_subparsers())
        args = p.parse_args(["respaldo", *map(traducir, orden)])
        try:
            if args.respaldo_cmd == "poner":  # sin asyncio.run: el test ya tiene su ciclo
                return restaurar.poner(args.archivo, args.datos)
            return cli._correr(args)
        except (paquete.RespaldoError, OSError) as e:
            raise pc.ProblemaError(str(e)) from e

    monkeypatch.setattr(pc, "imagen", imagen)
    monkeypatch.setattr(pc, "docker", lambda *_: None)
    monkeypatch.setattr(pc, "responde", lambda *_: "")
    monkeypatch.setattr(pc, "otro_disco", lambda conf, carpeta: carpeta != conf.pendientes)
    return c


def _una(carpeta: Path) -> Path:
    (archivo,) = pc.copias_en(carpeta)
    return archivo


def _nombres(archivo: Path) -> set[str]:
    with tarfile.open(archivo) as tar:
        return set(tar.getnames())


# ── crear ──


def test_la_copia_trae_lo_que_va_y_nada_mas(conf):
    assert pc.hacer(conf) == pc.AL_DIA
    archivo = _una(conf.destino)
    assert _nombres(archivo) == {
        *("stories.db", "manifiesto.json", "LEEME.txt", "banco/calabaza/cripta.png"),
        *("miniaturas/h1/bocetos/p.png", "miniaturas/h1/tanda_1/a.jpg"),
    }
    with tarfile.open(archivo) as tar:
        leeme = tar.extractfile("LEEME.txt").read().decode()
        todo = b"".join(tar.extractfile(m).read() for m in tar.getmembers())
    assert "OPENAI_API_KEY" in leeme and b"secreto-123" not in todo
    assert not pc.copias_en(conf.pendientes)


def test_si_nada_cambio_no_se_repite_y_si_la_anterior_se_rompio_si(conf):
    pc.hacer(conf)
    assert pc.hacer(conf) == pc.AL_DIA
    archivo = _una(conf.destino)
    archivo.write_bytes(b"rota")
    viejo = archivo.rename(archivo.with_name("storymaker-2020-01-01-000000.tar.gz"))
    assert pc.hacer(conf) == pc.AL_DIA
    assert len([p for p in pc.copias_en(conf.destino) if p != viejo]) == 1


def test_lo_nuevo_o_lo_que_no_se_entiende_va_entero(conf):
    _escribir(conf.datos / "reels/uno.mp4")
    with contextlib.closing(sqlite3.connect(conf.datos / "stories.db")) as con:
        con.execute("UPDATE thumbnail SET data = '{roto'")
        con.commit()
    assert pc.hacer(conf) == pc.AL_DIA
    nombres = _nombres(_una(conf.destino))
    assert {"reels/uno.mp4", "miniaturas/h1/tanda_1/a_foto.png"} <= nombres


def test_un_archivo_que_ya_faltaba_se_anota_y_no_frena(conf, capsys):
    (conf.datos / "miniaturas/h1/tanda_1/a.jpg").unlink()
    assert pc.hacer(conf) == pc.AL_DIA
    assert "Ya faltaban 1" in capsys.readouterr().out


def test_base_danada_no_deja_copia_ni_toca_las_buenas(conf, capsys):
    pc.hacer(conf)
    buena = _una(conf.destino)
    for cola in ("", "-wal", "-shm"):
        (conf.datos / f"stories.db{cola}").unlink(missing_ok=True)
    (conf.datos / "stories.db").write_bytes(b"esto no es una base" * 500)
    assert pc.hacer(conf) == pc.FALLO
    assert _una(conf.destino) == buena
    assert pc.leer_estado(conf)["resultado"] == "fallo"
    assert "dañada" in capsys.readouterr().out


# ── el disco de destino ──


def _sin_configurar(c):
    c.destino = None


def _no_existe(c):
    shutil.rmtree(c.destino)


def _sin_montar(c):  # la carpeta está, vacía: es la del disco del sistema
    (c.destino / pc.MARCA).unlink()


def _es_un_archivo(c):
    shutil.rmtree(c.destino)
    c.destino.write_text("")


def _solo_lectura(c):
    c.destino.chmod(0o500)


@pytest.mark.parametrize(
    "romper", [_sin_configurar, _no_existe, _sin_montar, _es_un_archivo, _solo_lectura]
)
def test_destino_que_no_anda_queda_en_pendientes_y_despues_se_lleva(conf, romper, capsys):
    destino = conf.destino
    romper(conf)
    assert pc.hacer(conf) == pc.EN_OTRO_LADO
    pendiente = _una(conf.pendientes)
    assert "DESTINO:" in capsys.readouterr().out
    assert not pc.copias_en(destino)
    assert "ultima_buena" not in pc.leer_estado(conf)
    # Vuelve el disco: a la noche siguiente se lleva sola, aunque nada haya cambiado.
    conf.destino = destino
    if destino.is_file():
        destino.unlink()
    elif destino.exists():
        destino.chmod(0o700)
    pc.preparar(conf)
    assert pc.hacer(conf) == pc.AL_DIA
    assert _una(destino).name == pendiente.name and not pc.copias_en(conf.pendientes)


def test_usa_el_segundo_destino_si_hay(conf, tmp_path):
    conf.destino_2 = tmp_path / "tercero"
    pc.preparar(conf)
    shutil.rmtree(conf.destino)
    assert pc.hacer(conf) == pc.EN_OTRO_LADO
    _una(conf.destino_2)
    assert "ultima_buena" in pc.leer_estado(conf)  # está en otro disco


def test_sin_lugar_no_borra_las_que_hay(conf, monkeypatch, capsys):
    pc.hacer(conf)
    _sumar_historia(conf.datos, "h2")
    real = shutil.disk_usage

    def lleno(ruta):
        u = real(ruta)
        return u._replace(free=10) if Path(ruta) == conf.destino else u

    monkeypatch.setattr(pc.shutil, "disk_usage", lleno)
    assert pc.hacer(conf) == pc.EN_OTRO_LADO
    assert len(pc.copias_en(conf.destino)) == len(pc.copias_en(conf.pendientes)) == 1
    assert "no hay lugar" in capsys.readouterr().out


def test_se_corta_a_la_mitad_de_la_copia(conf, monkeypatch):
    def cortar(a, b, *_):
        b.write(a.read(10))
        raise OSError(errno.EIO, "se desconectó")

    monkeypatch.setattr(pc.shutil, "copyfileobj", cortar)
    assert pc.hacer(conf) == pc.EN_OTRO_LADO
    assert [p.name for p in conf.destino.iterdir()] == [pc.MARCA]  # ni un pedazo
    _una(conf.pendientes)


def test_se_escribio_mal(conf, monkeypatch):
    monkeypatch.setattr(pc.shutil, "copyfileobj", lambda _a, b, *_: b.write(b"otra cosa"))
    assert pc.hacer(conf) == pc.EN_OTRO_LADO
    assert not pc.copias_en(conf.destino)


def test_mismo_disco_que_los_datos_avisa(conf, monkeypatch, capsys):
    monkeypatch.setattr(pc, "otro_disco", lambda *_: False)
    assert pc.hacer(conf) == pc.EN_OTRO_LADO
    assert "mismo disco" in capsys.readouterr().out
    assert "ultima_buena" not in pc.leer_estado(conf)


def test_sin_docker_falla_con_un_mensaje(conf, monkeypatch, capsys):
    def sin(*_):
        raise pc.ProblemaError("no está Docker")

    monkeypatch.setattr(pc, "imagen", sin)
    assert pc.hacer(conf) == pc.FALLO
    assert "no está Docker" in capsys.readouterr().out


def test_preparar_no_crea_la_ruta_de_un_disco_sin_montar(conf, tmp_path):
    conf.destino = tmp_path / "sin_montar" / "respaldos"
    assert pc.preparar(conf) == 1
    assert not (tmp_path / "sin_montar").exists()


def test_configuracion_que_falta_o_esta_rota(tmp_path, capsys):
    assert pc.leer_conf(tmp_path / "no.conf").destino is None
    (tmp_path / "rota.conf").write_bytes(b"\xff\xfe\x00=")
    assert pc.leer_conf(tmp_path / "rota.conf").destino is None
    (tmp_path / "a.conf").write_text("# nota\nPROYECTO=/p\nDESTINO='/d'\nDESTINO_2=\nbasura\n")
    c = pc.leer_conf(tmp_path / "a.conf")
    assert (c.datos, c.destino, c.destino_2) == (Path("/p/data/prod"), Path("/d"), None)
    assert capsys.readouterr().out.count("⚠") == 2


def test_con_la_ia_trabajando_espera_y_si_no_termina_copia_igual(conf, monkeypatch, capsys):
    esperas = []
    monkeypatch.setattr(pc, "en_curso", lambda _: 0 if len(esperas) > 1 else 1)
    monkeypatch.setattr(pc.time, "sleep", esperas.append)
    pc.esperar_a_la_ia(conf)
    assert len(esperas) == 2
    monkeypatch.setattr(pc, "en_curso", lambda _: 1)
    pc.esperar_a_la_ia(conf, hasta_s=0)
    assert "se copia igual" in capsys.readouterr().out


# ── cuántas quedan ──


def test_cuantas_quedan():
    hoy = date(2027, 6, 30)
    nombres = [f"storymaker-{hoy - timedelta(n)}-033000.tar.gz" for n in range(300)]
    extras = [f"storymaker-{hoy - timedelta(n)}-120000-antes-de-pase.tar.gz" for n in range(9)]
    quedan = set(nombres + extras) - set(pc.las_que_sobran(nombres + extras))
    assert set(nombres[:7]) <= quedan and set(extras[:5]) <= quedan
    assert not set(extras[5:]) & quedan
    comunes = {n for n in quedan if "antes" not in n}
    assert len({n[11:18] for n in comunes}) == 6  # seis meses
    assert 13 <= len(comunes) <= 17
    # Con la PC apagada mucho tiempo, las viejas no se van por viejas.
    assert pc.las_que_sobran(nombres[250:255]) == []


def test_la_limpieza_no_toca_otros_archivos(conf):
    ajeno = conf.destino / "fotos-del-viaje.tar.gz"
    ajeno.write_text("x")
    pc.hacer(conf)
    assert ajeno.exists()


# ── restaurar ──


def _hoy(conf) -> str:
    return pc.NOMBRE.match(_una(conf.destino).name)[1]


def _restaurar(conf, **mas) -> int:
    hoy = _hoy(conf)
    return pc.restaurar(conf, hoy, None, False, **{"preguntar": lambda _: hoy, **mas})


def test_restaurar_vuelve_a_la_fecha_y_guarda_lo_de_hoy(conf):
    pc.hacer(conf)
    _sumar_historia(conf.datos, "h2")
    _escribir(conf.datos / "miniaturas/h2/bocetos/z.png")
    (conf.banco / "calabaza/cripta.png").unlink()
    assert _restaurar(conf) == pc.AL_DIA
    assert _titulos(conf.datos) == ["h1"]
    assert (conf.datos / "miniaturas/h1/tanda_1/a.jpg").is_file()
    assert not (conf.datos / "miniaturas/h2").exists()
    assert (conf.datos / "backup_2026-01-01/stories.db").is_file()  # lo ajeno no se mueve
    assert (conf.banco / "calabaza/cripta.png").is_file()  # repuesto
    (aparte,) = conf.datos.glob("antes_de_restaurar_*")
    assert _titulos(aparte) == ["h1", "h2"]
    assert any("antes-de-restaurar" in p.name for p in pc.copias_en(conf.destino))


def test_si_el_sitio_no_vuelve_queda_como_estaba(conf, monkeypatch):
    pc.hacer(conf)
    _sumar_historia(conf.datos, "h2")
    monkeypatch.setattr(pc, "responde", lambda *_: "no respondió")
    assert _restaurar(conf) == pc.FALLO
    assert _titulos(conf.datos) == ["h1", "h2"]
    assert not list(conf.datos.glob("antes_de_restaurar_*"))


def test_sin_confirmar_no_toca_nada(conf):
    pc.hacer(conf)
    _sumar_historia(conf.datos, "h2")
    assert _restaurar(conf, preguntar=lambda _: "sí") == pc.FALLO
    assert _titulos(conf.datos) == ["h1", "h2"]


def test_copia_rota_o_fecha_que_no_esta(conf, capsys):
    pc.hacer(conf)
    _sumar_historia(conf.datos, "h2")
    archivo = _una(conf.destino)
    crudo = bytearray(archivo.read_bytes())
    crudo[len(crudo) // 2] ^= 0xFF
    archivo.write_bytes(crudo)
    assert _restaurar(conf) == pc.FALLO
    assert pc.restaurar(conf, "2001-01-01", None, False) == pc.FALLO
    assert pc.restaurar(conf, None, None, False) == pc.FALLO
    assert "Hay de: 20" in capsys.readouterr().out
    assert _titulos(conf.datos) == ["h1", "h2"]


def test_con_la_ia_trabajando_no_restaura(conf, monkeypatch):
    pc.hacer(conf)
    monkeypatch.setattr(pc, "en_curso", lambda _: 1)
    assert _restaurar(conf) == pc.FALLO


def test_si_no_puede_copiar_lo_de_hoy_no_toca_nada(conf, monkeypatch, capsys):
    pc.hacer(conf)
    monkeypatch.setattr(pc, "hacer", lambda *_: pc.FALLO)
    assert _restaurar(conf) == pc.FALLO
    assert "--sin-copia-previa" in capsys.readouterr().out
    assert not list(conf.datos.glob("antes_de_restaurar_*"))


@pytest.mark.parametrize("en_cual", range(1, 5))
def test_se_corta_en_cualquier_paso_de_la_mudanza(conf, monkeypatch, en_cual):
    pc.hacer(conf)
    archivo = _una(conf.destino)
    _sumar_historia(conf.datos, "h2")
    real, cuenta = Path.rename, []

    def rename(self, otro):
        cuenta.append(1)
        if len(cuenta) == en_cual:
            raise OSError(errno.EIO, "falló")
        return real(self, otro)

    monkeypatch.setattr(Path, "rename", rename)
    with pytest.raises(paquete.RespaldoError, match="quedó todo como estaba"):
        restaurar.poner(archivo, conf.datos)
    assert _titulos(conf.datos) == ["h1", "h2"]
    assert (conf.datos / "miniaturas/h1/tanda_1/a_foto.png").is_file()


def test_una_base_vieja_recibe_las_columnas_que_le_faltan(conf, tmp_path):
    hoy = tmp_path / "hoy.db"
    shutil.copy(conf.datos / "stories.db", hoy)
    with contextlib.closing(sqlite3.connect(conf.datos / "stories.db")) as con:
        con.execute("PRAGMA journal_mode = DELETE")
        con.execute("ALTER TABLE generated_narrative DROP COLUMN structure")
        con.commit()
    pc.hacer(conf)
    r = restaurar.poner(_una(conf.destino), conf.datos, hoy)
    assert r["columnas"] == ["generated_narrative.structure"]
    assert _titulos(conf.datos) == ["h1"]


def test_una_base_de_antes_de_las_miniaturas(conf):
    with contextlib.closing(sqlite3.connect(conf.datos / "stories.db")) as con:
        con.execute("DROP TABLE thumbnail")
        con.commit()
    assert pc.hacer(conf) == pc.AL_DIA
    assert _restaurar(conf) == pc.AL_DIA


# ── el botón del inicio y la automática ──


def _hace(**cuanto) -> str:
    return (datetime.now().astimezone() - timedelta(**cuanto)).isoformat()


def _ver(conf):
    return aviso.mirar(conf.propia)


def test_sin_instalar_no_hay_nada_para_decir(conf):
    assert _ver(conf).clave == "nada"


def test_cuando_toca(conf):
    pc.atender(conf)  # la primera vez, sin ninguna copia, se hace sola
    assert _ver(conf).clave == "hecha" and _ver(conf).de_fondo
    for dias, clave in ((2, "nada"), (6.9, "nada"), (7.1, "toca"), (30, "toca")):
        pc.guardar_estado(conf, ultima_buena=_hace(days=dias), intento=_hace(days=dias))
        assert _ver(conf).clave == clave
    assert _ver(conf).boton and "30 días" in _ver(conf).texto


def test_el_boton_de_punta_a_punta(conf, monkeypatch):
    pc.hacer(conf)
    pc.guardar_estado(conf, atiende=_hace(hours=1), ultima_buena=_hace(days=8), intento="")
    pedida = aviso.pedir(conf.propia)
    assert pedida.clave == "en_curso" and pedida.pedido
    # Otra persona la toca a la vez: se suma a la misma, y no figura como suya.
    otra = aviso.pedir(conf.propia)
    assert otra.clave == "en_curso" and not otra.pedido
    pasos, real = [], pc.anotar_paso
    monkeypatch.setattr(pc, "anotar_paso", lambda c, p: (real(c, p), pasos.append(_ver(c).texto)))
    _sumar_historia(conf.datos, "h2")
    assert pc.atender(conf) == pc.AL_DIA
    assert pasos[-1] == "Guardando en el otro disco…" and "Juntando todo…" in pasos
    fin = _ver(conf)
    assert fin.clave == "hecha" and fin.pedido == pedida.pedido and not fin.de_fondo
    assert "ya la hizo alguien, hoy a las" in fin.texto and "Listo" in fin.texto_propio
    # Quien llega tarde se entera y no se hace otra.
    assert aviso.pedir(conf.propia).clave == "hecha"
    assert not (conf.propia / "pedido.json").exists()


def test_una_pagina_vieja_no_hace_otra(conf):
    pc.hacer(conf, por="pedido", pedido="x")
    pc.guardar_estado(conf, ultima_buena=_hace(days=3), intento=_hace(days=3))
    r = aviso.pedir(conf.propia)
    assert r.clave == "hecha" and "el " in r.texto and not r.de_fondo
    assert not (conf.propia / "pedido.json").exists()


def test_si_la_pc_no_atiende_se_dice(conf):
    pc.guardar_estado(conf, atiende=_hace(days=9), ultima_buena=_hace(days=9))
    aviso.pedir(conf.propia)
    tarde = datetime.now().astimezone() + timedelta(seconds=90)
    assert aviso.mirar(conf.propia, tarde).clave == "fallo"
    # Y si el horario nunca se prendió, no se ofrece un botón que no anda.
    (conf.propia / "pedido.json").unlink()
    (conf.propia / "estado.json").write_text(json.dumps({"ultima_buena": _hace(days=11)}))
    assert _ver(conf).clave == "toca" and not _ver(conf).boton


def test_sin_el_otro_disco_y_cuando_falla(conf, monkeypatch):
    shutil.rmtree(conf.destino)
    assert pc.hacer(conf, por="pedido", pedido="x") == pc.EN_OTRO_LADO
    assert _ver(conf).clave == "otro_lado" and _ver(conf).boton
    assert aviso.pedir(conf.propia).clave == "en_curso"  # «Probar de nuevo»

    def sin(*_):
        raise pc.ProblemaError("no está Docker")

    monkeypatch.setattr(pc, "imagen", sin)
    assert pc.atender(conf) == pc.FALLO
    assert _ver(conf).clave == "fallo" and "no está Docker" in _ver(conf).texto


def test_se_hace_sola_a_los_diez_dias(conf):
    pc.hacer(conf)
    pc.guardar_estado(conf, ultima_buena=_hace(days=9), intento=_hace(days=9))
    pc.atender(conf)
    assert _ver(conf).clave == "toca"  # todavía espera a alguien
    pc.guardar_estado(conf, ultima_buena=_hace(days=10, hours=1))
    pc.atender(conf)
    assert _ver(conf).clave == "hecha" and "se hizo sola" in _ver(conf).texto
    assert pc.se_hace_sola({"resultado": "fallo", "intento": _hace(hours=1)})
    assert not pc.se_hace_sola({"resultado": "en_otro_lado", "intento": _hace(hours=1)})
    assert pc.se_hace_sola({"resultado": "en_otro_lado", "intento": _hace(hours=25)})


def test_una_que_se_corto_no_queda_girando(conf):
    pc.hacer(conf)
    pc.anotar_paso(conf, "juntando")
    assert _ver(conf).clave == "en_curso"
    pc.atender(conf)
    assert _ver(conf).clave == "hecha"


def test_los_pasos_llegan_desde_el_contenedor(conf, monkeypatch):
    falso = conf.datos.parent / "bin"
    _escribir(falso / "docker", '#!/bin/sh\necho \'{"paso": "comprobando"}\'\necho \'{"a": 1}\'\n')
    (falso / "docker").chmod(0o755)
    monkeypatch.setenv("PATH", f"{falso}:/usr/bin:/bin")
    conf.pendientes.mkdir(parents=True)
    assert IMAGEN(conf, "crear") == {"a": 1}
    assert pc.leer_estado(conf)["paso"] == "comprobando"
    _escribir(falso / "docker", "#!/bin/sh\necho 'se rompió' >&2\nexit 1\n")
    with pytest.raises(pc.ProblemaError, match="se rompió"):
        IMAGEN(conf, "crear")


async def test_por_la_api_y_en_vivo(conf):
    pc.guardar_estado(conf, atiende=_hace(hours=1), ultima_buena=_hace(days=8))
    cola, _ = event_bus.subscribe(GLOBAL_CHANNEL)
    vigia = asyncio.create_task(respaldo_router.vigilar(0.01))
    await asyncio.sleep(0.02)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        assert (await c.get("/api/v1/respaldo")).json()["clave"] == "toca"
        assert (await c.post("/api/v1/respaldo")).json()["clave"] == "en_curso"
    ev = await asyncio.wait_for(cola.get(), 2)
    assert ev.event.value == "respaldo" and ev.data["clave"] == "en_curso"
    vigia.cancel()
    event_bus.unsubscribe(GLOBAL_CHANNEL, cola)
