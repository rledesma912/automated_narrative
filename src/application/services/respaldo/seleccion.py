"""Qué va en la copia (Spec-990 §2, D5–D7). Sin disco: recibe los datos y dice qué archivos.

Trabaja sobre los JSON tal cual (no sobre los modelos) para no perder un campo que este
código no conozca.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import PurePosixPath

# D6: lo que hace falta para cambiarle el color y el texto a una foto ya hecha.
PARA_EDITAR = ("_sin_color.png", "_alfa.png")
YA_PROBO = 99


@dataclass
class Seleccion:
    datos: dict  # lo mismo, sin lo que queda afuera (D7)
    archivos: set[str] = field(default_factory=set)  # los que se nombran: tienen que estar
    opcionales: set[str] = field(default_factory=set)  # si no están, no falta nada


def _sumar(destino: set[str], ruta: object) -> None:
    """Una ruta relativa a la carpeta. Nada que se escape de ella."""
    if isinstance(ruta, str) and ruta:
        p = PurePosixPath(ruta)
        if not p.is_absolute() and ".." not in p.parts:
            destino.add(str(p))


def _tanda_elegida(tanda: dict) -> bool:
    return any(x.get("elegida") for x in [*tanda.get("images", []), *tanda.get("titles", [])])


def _solo_lo_elegido(tanda: dict) -> dict:
    """Las fotos elegidas y las que tienen elegida su copia con texto, con sus textos."""
    titulos = tanda.get("titles", [])
    quedan = {i["template"] for i in tanda["images"] if i.get("elegida")}
    quedan |= {t["template"] for t in titulos if t.get("elegida")}
    return {
        **tanda,
        "images": [i for i in tanda["images"] if i["template"] in quedan],
        "titles": [t for t in titulos if t["template"] in quedan],
    }


def miniatura(original: dict) -> Seleccion:
    """Si no eligió ninguna, todas. Si eligió, las elegidas y las tandas que hizo después."""
    s = Seleccion(copy.deepcopy(original))
    datos = s.datos
    tandas = datos.get("batches", [])
    ultima = max((n for n, t in enumerate(tandas) if _tanda_elegida(t)), default=-1)
    tandas = [_solo_lo_elegido(t) if n <= ultima else t for n, t in enumerate(tandas)]
    datos["batches"] = tandas = [t for t in tandas if t["images"]]

    entrada = datos.get("input", {})
    _sumar(s.archivos, entrada.get("character_sketch"))
    _sumar(s.archivos, entrada.get("scene_sketch"))
    for pieza in datos.get("parts", {}).values():
        _sumar(s.archivos, pieza.get("file"))
    if datos.get("mockup"):
        s.opcionales |= {"mockup/1.png", "mockup/2.png"}
    for n, tanda in enumerate(tandas):
        for i in tanda["images"]:
            _sumar(s.archivos, i["file"])
            if n == len(tandas) - 1 or i.get("elegida"):
                for cola in PARA_EDITAR:
                    _sumar(s.opcionales, i["file"].rsplit(".", 1)[0] + cola)
        for t in tanda.get("titles", []):
            _sumar(s.archivos, t["file"])
    return s


def calabaza(original: dict) -> Seleccion:
    """Un intro o un outro: la voz, el MP4 y, de cada frase, la toma elegida (o todas)."""
    s = Seleccion(copy.deepcopy(original))
    datos = s.datos
    _sumar(s.archivos, datos.get("voz"))
    for oracion in datos.get("oraciones", []):
        _sumar(s.archivos, oracion.get("archivo"))
    for frase in datos.get("tomas", {}).values():
        elegida = frase.get("elegida")
        if any(t["semilla"] == elegida for t in frase["tomas"]):
            if len(frase["tomas"]) > 1:
                # Sin las otras parecería que falta generarlas: ya probó todo lo que iba a probar.
                frase["probadas"] = max(frase.get("probadas", 0), YA_PROBO)
            frase["tomas"] = [t for t in frase["tomas"] if t["semilla"] == elegida]
        for toma in frase["tomas"]:
            _sumar(s.archivos, toma.get("archivo"))
            _sumar(s.archivos, toma.get("ver"))
    if datos.get("armado"):
        _sumar(s.archivos, datos["armado"].get("mp4"))  # el ZIP no va (D3): se vuelve a armar
    return s
