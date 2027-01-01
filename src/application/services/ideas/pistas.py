"""Las pistas de una idea, sin IA (Spec-980 §4): a qué se parece y qué trae ya muy usado.

Compara palabras, no significados: la misma historia contada con otras palabras no aparece.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from src.application.services.ideas.config import ideas_config
from src.application.services.recursos_gastados import hechos

_MIN_LETRAS = 4


@dataclass(frozen=True)
class Texto:
    """Algo con qué comparar: una historia o otra idea."""

    tipo: str  # historia | idea
    id: str
    titulo: str
    texto: str


@dataclass(frozen=True)
class Parecida:
    tipo: str
    id: str
    titulo: str
    palabras: list[str]  # las que comparten, la más rara primero


def _sin_tildes(palabra: str) -> str:
    plano = unicodedata.normalize("NFKD", palabra)
    return "".join(c for c in plano if not unicodedata.combining(c))


@lru_cache
def _vacias() -> frozenset[str]:
    return frozenset(ideas_config().palabras_vacias.split())


def _raiz(plana: str) -> str:
    """«muertos», «muertas» y «muerto» son la misma palabra: sin plural ni género."""
    if len(plana) > 5 and plana.endswith("es") and plana[-3] not in "aeiou":
        plana = plana[:-2]
    elif plana.endswith("s"):
        plana = plana[:-1]
    return plana[:-1] if len(plana) > 4 and plana[-1] in "aoe" else plana


def palabras(texto: str) -> dict[str, str]:
    """Las palabras importantes: raíz → cómo está escrita la primera vez."""
    out: dict[str, str] = {}
    for palabra in re.findall(r"[^\W\d_]+", texto.lower()):
        plana = _sin_tildes(palabra)
        if len(plana) >= _MIN_LETRAS and plana not in _vacias():
            out.setdefault(_raiz(plana), palabra)
    return out


def parecidas(texto: str, otros: list[Texto]) -> list[Parecida]:
    """Lo que más se parece a la idea. Una palabra rara pesa más que una que está en todos."""
    cfg = ideas_config().parecido
    mias = palabras(texto)
    if len(mias) < cfg.minimo_palabras or not otros:
        return []
    suyas = [set(palabras(f"{o.titulo} {o.texto}")) for o in otros]
    en_cuantos = Counter(p for conjunto in suyas for p in conjunto)
    total = len(otros) + 1
    tope = max(2, cfg.muy_comun * len(otros))
    pesos = {p: math.log(total / (en_cuantos[p] + 1)) + 1 for p in mias if en_cuantos[p] <= tope}
    todo = sum(pesos.values())
    encontradas: list[tuple[float, Parecida]] = []
    for otro, conjunto in zip(otros, suyas, strict=True):
        comunes = sorted((p for p in pesos if p in conjunto), key=lambda p: (-pesos[p], p))
        if len(comunes) < cfg.minimo_palabras:
            continue
        parte = sum(pesos[p] for p in comunes) / todo
        if parte < cfg.minimo_parte:
            continue
        muestra = [mias[p] for p in comunes[: cfg.muestra]]
        encontradas.append((parte, Parecida(otro.tipo, otro.id, otro.titulo, muestra)))
    encontradas.sort(key=lambda x: -x[0])
    return [p for _, p in encontradas[: cfg.maximo]]


def muy_usado(texto: str) -> list[str]:
    """Los hechos de manual que trae la idea (`config/recursos_gastados.yaml`, Spec-680)."""
    return [r.nombre for r in hechos() if r.en(texto)]


def comienzo(texto: str, maximo: int = 80) -> str:
    """El comienzo de la idea, para nombrarla: la primera oración, cortada entre palabras."""
    renglon = texto.strip().split("\n", 1)[0]
    oracion = re.split(r"(?<=[.!?…])\s", renglon, maxsplit=1)[0].strip().rstrip(".,;:")
    if len(oracion) <= maximo:
        return oracion
    corte = oracion[: maximo - 1]
    return (corte.rsplit(" ", 1)[0] if " " in corte else corte).rstrip(" ,;:") + "…"
