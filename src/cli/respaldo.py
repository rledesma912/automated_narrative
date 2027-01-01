"""`python -m src respaldo …` (Spec-990): la parte de la copia que conoce los datos.

La llama `scripts/respaldo/respaldo.py` adentro de un contenedor con la imagen de producción.
La respuesta es la última línea, en JSON (antes puede ir `{"paso": …}`, para contar en qué anda); un error va con `{"error": …}` y código 1.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from pathlib import Path

from src.application.services.respaldo import paquete, restaurar
from src.config import settings
from src.infrastructure.database.connection import init_db


def sumar(subparsers) -> None:
    p = subparsers.add_parser("respaldo", help="La copia para volver a una fecha (Spec-990)")
    sub = p.add_subparsers(dest="respaldo_cmd", required=True)
    crear = sub.add_parser("crear")
    crear.add_argument("--datos", type=Path, required=True)
    crear.add_argument("--banco", type=Path)
    crear.add_argument("--salida", type=Path, required=True)
    crear.add_argument("--motivo", default="")
    crear.add_argument("--version-del-sistema", default="")
    crear.add_argument("--claves", default="", help="los nombres, separados por comas")
    crear.add_argument("--si-cambio", default="", help="la huella de la última copia")
    comprobar = sub.add_parser("comprobar")
    comprobar.add_argument("archivo", type=Path)
    poner = sub.add_parser("poner")
    poner.add_argument("archivo", type=Path)
    poner.add_argument("--datos", type=Path, required=True)
    deshacer = sub.add_parser("deshacer")
    deshacer.add_argument("aparte")
    deshacer.add_argument("--datos", type=Path, required=True)


def _base_de_hoy(carpeta: Path) -> Path:
    """Una base vacía con el esquema de este código, para comparar."""
    base = carpeta / "hoy.db"
    settings.database_url = f"sqlite+aiosqlite:///{base}"
    asyncio.run(init_db())
    return base


def _correr(args: argparse.Namespace) -> dict:
    if args.respaldo_cmd == "crear":
        return paquete.crear(
            args.datos,
            args.banco,
            args.salida,
            motivo=args.motivo,
            version=args.version_del_sistema,
            claves=[c for c in args.claves.split(",") if c],
            si_cambio=args.si_cambio,
            avisar=lambda paso: print(json.dumps({"paso": paso}), flush=True),
        )
    if args.respaldo_cmd == "comprobar":
        return paquete.comprobar(args.archivo, args.archivo.parent)
    if args.respaldo_cmd == "poner":
        with tempfile.TemporaryDirectory() as tmp:
            return restaurar.poner(args.archivo, args.datos, _base_de_hoy(Path(tmp)))
    restaurar.deshacer(args.datos / args.aparte, args.datos)
    return {"deshecho": True}


def correr(args: argparse.Namespace) -> int:
    try:
        print(json.dumps(_correr(args), ensure_ascii=False))
        return 0
    except (paquete.RespaldoError, OSError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
