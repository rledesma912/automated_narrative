"""El archivo de la copia (Spec-990): crearlo y comprobar que sirve.

Ante la duda, entra: lo que no se entiende (un JSON roto, una carpeta nueva que este código
no conoce) va entero y queda anotado en `manifiesto.json`. Lo que frena una copia es solo lo
que la haría inútil: una base dañada, falta de lugar o un archivo que no quedó bien.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tarfile
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from src.application.services.respaldo import seleccion
from src.messages import message
from src.utils.timezone import now_argentina

FORMATO = 1
BASE = "stories.db"
MANIFIESTO = "manifiesto.json"
ESTADO = "estado.json"
CONOCIDAS = ("miniaturas", "calabaza")
# Lo que nunca va (D3): copias y exportaciones viejas, el tablero y lo nuestro.
AFUERA = re.compile(
    r"^(backups?$|backup_|export_|pre_|migracion_|antes_de_restaurar_|tablero|respaldo$|\.|stories\.db)"
)
_LEEME = Path(__file__).resolve().parents[4] / "config" / "respaldo" / "LEEME.txt"
_MARGEN = 50 * 2**20


class RespaldoError(Exception):
    """La copia no se pudo hacer, o no sirve. El mensaje es para mostrar."""


def _error(clave: str, **datos: object) -> RespaldoError:
    return RespaldoError(message(f"respaldo.{clave}", **datos))


def _sha(ruta: Path) -> str:
    with ruta.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _cuentas(con: sqlite3.Connection) -> dict[str, int]:
    tablas = [
        r[0]
        for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    ]
    return {t: con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in sorted(tablas)}


def _filas_de_miniaturas(con: sqlite3.Connection) -> list[tuple[str, str]]:
    """Ninguna si la base es de antes de la Spec-790."""
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='thumbnail'").fetchone():
        return []
    return con.execute("SELECT story_id, data FROM thumbnail").fetchall()


def _copiar_base(origen: Path, destino: Path) -> dict[str, int]:
    """Una foto de la base, aunque se la esté usando. Controla que esté sana."""
    if not origen.is_file():
        raise _error("sin_base", ruta=origen)
    try:
        fuente = sqlite3.connect(f"file:{origen}?mode=ro", uri=True, timeout=30)
        copia = sqlite3.connect(destino)
        try:
            fuente.backup(copia)
            sana = copia.execute("PRAGMA integrity_check").fetchone()[0]
            if sana != "ok":
                raise _error("base_danada", detalle=sana)
            copia.execute("PRAGMA journal_mode = DELETE")
            return _cuentas(copia)
        finally:
            copia.close()
            fuente.close()
    except sqlite3.Error as e:
        raise _error("base_danada", detalle=e) from e


class _Armado:
    """Junta en una carpeta lo que va en la copia."""

    def __init__(self, datos: Path, destino: Path) -> None:
        self.datos, self.destino = datos, destino
        self.avisos: list[str] = []
        self.faltaban: list[str] = []  # se nombran, pero ya no estaban antes de copiar

    def _poner(self, rel: Path, obligatorio: bool = True, desde: Path | None = None) -> None:
        origen = desde or self.datos / rel
        try:
            destino = self.destino / rel
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origen, destino)
        except FileNotFoundError:
            if obligatorio:
                self.faltaban.append(rel.as_posix())

    def carpeta_entera(self, rel: Path, desde: Path | None = None) -> None:
        raiz = desde or self.datos / rel
        for p in sorted(raiz.rglob("*")):
            if p.is_file() and not p.is_symlink():
                self._poner(rel / p.relative_to(raiz), obligatorio=False, desde=p)

    def _elegidos(self, carpeta: Path, s: seleccion.Seleccion) -> None:
        for nombre in sorted(s.archivos):
            self._poner(carpeta / nombre)
        for nombre in sorted(s.opcionales - s.archivos):
            self._poner(carpeta / nombre, obligatorio=False)

    def miniaturas(self, con: sqlite3.Connection) -> None:
        for story_id, crudo in _filas_de_miniaturas(con):
            carpeta = Path("miniaturas") / story_id
            try:
                s = seleccion.miniatura(json.loads(crudo))
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                self.avisos.append(message("respaldo.entera", carpeta=carpeta, detalle=repr(e)))
                self.carpeta_entera(carpeta)
                continue
            con.execute(
                "UPDATE thumbnail SET data = ? WHERE story_id = ?",
                (json.dumps(s.datos, ensure_ascii=False), story_id),
            )
            self._elegidos(carpeta, s)

    def calabaza(self, relatos: set[str]) -> None:
        for estado in sorted((self.datos / "calabaza").glob(f"*/*/{ESTADO}")):
            carpeta = estado.parent.relative_to(self.datos)
            if carpeta.parts[1] not in relatos:
                continue  # el relato ya se borró
            try:
                s = seleccion.calabaza(json.loads(estado.read_text(encoding="utf-8")))
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                self.avisos.append(message("respaldo.entera", carpeta=carpeta, detalle=repr(e)))
                self.carpeta_entera(carpeta)
                continue
            destino = self.destino / carpeta / ESTADO
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(json.dumps(s.datos, ensure_ascii=False, indent=1), encoding="utf-8")
            self._elegidos(carpeta, s)

    def lo_desconocido(self) -> None:
        """Algo nuevo en los datos que nadie sumó acá (por ejemplo, los reels): va entero."""
        for p in sorted(self.datos.iterdir()):
            if p.name in CONOCIDAS or AFUERA.match(p.name) or p.is_symlink():
                continue
            self.avisos.append(message("respaldo.desconocido", nombre=p.name))
            if p.is_dir():
                self.carpeta_entera(Path(p.name))
            else:
                self._poner(Path(p.name), obligatorio=False)


def _archivos(carpeta: Path) -> dict[str, dict]:
    return {
        p.relative_to(carpeta).as_posix(): {"bytes": p.stat().st_size, "sha256": _sha(p)}
        for p in sorted(carpeta.rglob("*"))
        if p.is_file()
    }


def _huella(carpeta: Path, archivos: dict[str, dict]) -> str:
    """Qué dice la copia, sin la fecha (D10). De la base, el contenido y no los bytes."""
    h = hashlib.sha256()
    con = sqlite3.connect(carpeta / BASE)
    try:
        for linea in con.iterdump():
            h.update(linea.encode("utf-8", "surrogatepass"))
    finally:
        con.close()
    for nombre, datos in archivos.items():
        if nombre != BASE:
            h.update(f"{nombre}\0{datos['sha256']}\0".encode())
    return h.hexdigest()


def _empaquetar(carpeta: Path, destino: Path) -> None:
    with (
        destino.open("wb") as crudo,
        gzip.GzipFile(filename="", fileobj=crudo, mode="wb", compresslevel=6, mtime=0) as gz,
        tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar,
    ):
        for p in sorted(carpeta.rglob("*")):
            if p.is_file():
                tar.add(p, arcname=p.relative_to(carpeta).as_posix(), recursive=False)
    with destino.open("rb") as f:
        os.fsync(f.fileno())


def crear(
    datos: Path,
    banco: Path | None,
    salida: Path,
    *,
    motivo: str = "",
    version: str = "",
    claves: list[str] | None = None,
    si_cambio: str = "",
    avisar: Callable[[str], None] = lambda _paso: None,
    ahora: datetime | None = None,
) -> dict:
    """Arma la copia en `salida` y la comprueba. Devuelve su resumen, o `sin_cambios`."""
    ahora = ahora or now_argentina()
    salida.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".armando-", dir=salida) as tmp:
        carpeta = Path(tmp) / "copia"
        carpeta.mkdir()
        try:
            cuentas = _copiar_base(datos / BASE, carpeta / BASE)
            armado = _Armado(datos, carpeta)
            con = sqlite3.connect(carpeta / BASE)
            try:
                relatos = {r[0] for r in con.execute("SELECT id FROM generated_narrative")}
                armado.miniaturas(con)
                con.commit()
            finally:
                con.close()
            armado.calabaza(relatos)
            armado.lo_desconocido()
            if banco and banco.is_dir():
                armado.carpeta_entera(Path("banco"), desde=banco)
            else:
                armado.avisos.append(message("respaldo.sin_banco"))
            archivos = _archivos(carpeta)
            huella = _huella(carpeta, archivos)
            if si_cambio and huella == si_cambio:
                return {"sin_cambios": True, "huella": huella}
            manifiesto = {
                "formato": FORMATO,
                "fecha": ahora.isoformat(timespec="seconds"),
                "motivo": motivo,
                "version": version,
                "claves": sorted(claves or []),
                "huella": huella,
                "cuentas": cuentas,
                "faltaban": armado.faltaban,
                "avisos": armado.avisos,
                "archivos": archivos,
            }
            (carpeta / MANIFIESTO).write_text(
                json.dumps(manifiesto, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            (carpeta / "LEEME.txt").write_text(
                _LEEME.read_text(encoding="utf-8").format(
                    fecha=ahora.strftime("%d/%m/%Y %H:%M"),
                    version=version or "?",
                    claves="\n".join(f"  - {c}" for c in sorted(claves or [])) or "  -",
                ),
                encoding="utf-8",
            )
            peso = sum(a["bytes"] for a in archivos.values())
            if shutil.disk_usage(salida).free < 2 * peso + _MARGEN:  # el archivo y abrirlo
                raise _error("sin_lugar", mb=(2 * peso + _MARGEN) // 2**20)
            cola = f"-{motivo}" if motivo else ""
            nombre = f"storymaker-{ahora.strftime('%Y-%m-%d-%H%M%S')}{cola}.tar.gz"
            listo = Path(tmp) / nombre
            _empaquetar(carpeta, listo)
        except OSError as e:
            raise _error("disco", detalle=e) from e
        avisar("comprobando")
        resumen = comprobar(listo, Path(tmp))
        sha = _sha(listo)
        listo.chmod(0o644)
        listo.replace(salida / nombre)
    return {**resumen, "archivo": nombre, "sha256": sha, "bytes": (salida / nombre).stat().st_size}


def abrir(archivo: Path, destino: Path) -> dict:
    """Saca todo a `destino` y controla que cada archivo sea el que se guardó."""
    try:
        with tarfile.open(archivo, "r:gz") as tar:
            tar.extractall(destino, filter="data")
        manifiesto = json.loads((destino / MANIFIESTO).read_text(encoding="utf-8"))
        formato, esperados = manifiesto["formato"], manifiesto["archivos"]
    except (OSError, EOFError, tarfile.TarError, ValueError, KeyError) as e:
        raise _error("no_abre", archivo=archivo.name, detalle=e) from e
    if formato > FORMATO:
        raise _error("mas_nueva", archivo=archivo.name)
    encontrados = _archivos(destino)
    for nombre, dato in esperados.items():
        if encontrados.get(nombre) != dato:
            raise _error("no_coincide", archivo=archivo.name, detalle=nombre)
    return manifiesto


def _nombrados(carpeta: Path) -> set[str]:
    """Todos los archivos que nombran la base y los estados de la copia."""
    out: set[str] = set()
    con = sqlite3.connect(carpeta / BASE)
    try:
        filas = _filas_de_miniaturas(con)
    finally:
        con.close()
    pares = [(f"miniaturas/{sid}", d, seleccion.miniatura) for sid, d in filas]
    pares += [
        (p.parent.relative_to(carpeta).as_posix(), p.read_text("utf-8"), seleccion.calabaza)
        for p in (carpeta / "calabaza").glob(f"*/*/{ESTADO}")
    ]
    for base, crudo, elegir in pares:
        try:
            out |= {f"{base}/{a}" for a in elegir(json.loads(crudo)).archivos}
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # el que no se entiende fue entero, con su aviso
    return out


def controlar(carpeta: Path, manifiesto: dict, nombre: str) -> None:
    """La base está sana, tiene lo mismo que al copiar y no nombra archivos que no están."""
    try:
        con = sqlite3.connect(carpeta / BASE)
        try:
            sana = con.execute("PRAGMA integrity_check").fetchone()[0]
            cuentas = _cuentas(con)
        finally:
            con.close()
        faltan = {n for n in _nombrados(carpeta) if not (carpeta / n).is_file()}
    except sqlite3.Error as e:
        raise _error("no_coincide", archivo=nombre, detalle=e) from e
    if sana != "ok" or cuentas != manifiesto["cuentas"]:
        raise _error("no_coincide", archivo=nombre, detalle=BASE)
    if nuevos := sorted(faltan - set(manifiesto["faltaban"])):
        raise _error("no_coincide", archivo=nombre, detalle=nuevos[0])


def comprobar(archivo: Path, trabajo: Path) -> dict:
    """Abre la copia en una carpeta aparte y la controla entera (D9)."""
    with tempfile.TemporaryDirectory(prefix=".probando-", dir=trabajo) as tmp:
        manifiesto = abrir(archivo, Path(tmp))
        controlar(Path(tmp), manifiesto, archivo.name)
    return {k: v for k, v in manifiesto.items() if k != "archivos"} | {
        "cuantos": len(manifiesto["archivos"])
    }
