"""Poner una copia en el lugar de los datos, y deshacerlo (Spec-990 §4).

Nada se borra: lo que había pasa entero a `antes_de_restaurar_<fecha>/`, con un `mudanza.json`
que dice en qué quedó. Si se corta la luz en el medio, `deshacer` lo vuelve a su lugar. Se corre
con el sitio frenado (lo frena `scripts/respaldo/respaldo.py`).
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

from src.application.services.respaldo.paquete import (
    AFUERA,
    BASE,
    MANIFIESTO,
    RespaldoError,
    _error,
    abrir,
    controlar,
)
from src.utils.timezone import now_argentina

MUDANZA = "mudanza.json"
_DE_LA_BASE = (BASE, f"{BASE}-wal", f"{BASE}-shm")


def _de_los_datos(datos: Path) -> list[str]:
    """Lo que se reemplaza: la base y todo lo que una copia lleva."""
    return sorted(
        p.name for p in datos.iterdir() if p.name in _DE_LA_BASE or not AFUERA.match(p.name)
    )


def _nombre(x: str) -> str:
    return '"' + x.replace('"', '""') + '"'


def poner_al_dia(base: Path, actual: Path) -> list[str]:
    """Una copia vieja puede no tener columnas de hoy: se agregan vacías, antes de ponerla.

    `actual` es una base recién creada por este código. Las tablas nuevas las crea solo el
    arranque (`init_db`)."""
    sumadas = []
    nueva, vieja = sqlite3.connect(actual), sqlite3.connect(base)
    try:
        tablas = "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        for (tabla,) in vieja.execute(tablas).fetchall():
            info = f"PRAGMA table_info({_nombre(tabla)})"
            tiene = {c[1] for c in vieja.execute(info)}
            for _, columna, tipo, obligatoria, defecto, _pk in nueva.execute(info).fetchall():
                if columna in tiene:
                    continue
                sql = f"ALTER TABLE {_nombre(tabla)} ADD COLUMN {_nombre(columna)} {tipo}"
                sql += " NOT NULL" if obligatoria else ""
                sql += f" DEFAULT {defecto}" if defecto is not None else ""
                vieja.execute(sql)
                sumadas.append(f"{tabla}.{columna}")
        vieja.commit()
    except sqlite3.Error as e:
        raise _error("esquema_viejo", detalle=e) from e
    finally:
        nueva.close()
        vieja.close()
    return sumadas


def poner(archivo: Path, datos: Path, esquema: Path | None = None) -> dict:
    """Devuelve el resumen y la carpeta donde quedó lo que había."""
    datos.mkdir(parents=True, exist_ok=True)
    aparte = datos / f"antes_de_restaurar_{now_argentina().strftime('%Y-%m-%d-%H%M%S')}"
    with tempfile.TemporaryDirectory(prefix=".restaurando-", dir=datos) as tmp:
        nuevo = Path(tmp)
        manifiesto = abrir(archivo, nuevo)
        controlar(nuevo, manifiesto, archivo.name)
        sumadas = poner_al_dia(nuevo / BASE, esquema) if esquema else []
        entran = sorted(
            p.name for p in nuevo.iterdir() if p.name not in (MANIFIESTO, "LEEME.txt", "banco")
        )
        habia = _de_los_datos(datos)
        aparte.mkdir()
        (aparte / MUDANZA).write_text(json.dumps({"habia": habia, "entran": entran}), "utf-8")
        try:
            for nombre in habia:
                (datos / nombre).rename(aparte / nombre)
            for nombre in entran:
                (nuevo / nombre).rename(datos / nombre)
        except OSError as e:
            deshacer(aparte, datos)
            raise _error("no_se_pudo_poner", detalle=e) from e
    resumen = {k: v for k, v in manifiesto.items() if k != "archivos"}
    return {**resumen, "aparte": aparte.name, "columnas": sumadas}


def deshacer(aparte: Path, datos: Path) -> None:
    """Vuelve a dejar lo que había. Sirve también si la mudanza quedó por la mitad."""
    try:
        mudanza = json.loads((aparte / MUDANZA).read_text("utf-8"))
    except (OSError, ValueError) as e:
        raise _error("sin_mudanza", carpeta=aparte.name, detalle=e) from e
    # Solo se saca lo que entró. Lo de antes que todavía no se había corrido es lo bueno: si la
    # mudanza se cortó justo entre la base y su `-wal`, ahí está lo último que se guardó.
    for nombre in _de_los_datos(datos):
        if (aparte / nombre).exists() or nombre not in mudanza["habia"]:
            puesto = datos / nombre
            shutil.rmtree(puesto) if puesto.is_dir() else puesto.unlink()
    for nombre in mudanza["habia"]:
        if (aparte / nombre).exists():
            (aparte / nombre).rename(datos / nombre)
    (aparte / MUDANZA).unlink()
    aparte.rmdir()


__all__ = ["RespaldoError", "deshacer", "poner"]
