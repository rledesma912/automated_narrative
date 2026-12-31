"""Qué movimiento hace la Calabaza en cada frase (Spec-910 P4).

La IA propone (el movimiento y la palabra fuerte de cada frase) y el código manda: los planos se
alternan (dos frases seguidas con el mismo encuadre cortan mal), ninguno se repite en el video y
todos alcanzan a hacerse en su frase. Lucas cambia el que quiera. Si la IA no atiende o elige algo
que no va, elige el código por el uso: siempre queda un plan.
"""

import re
import unicodedata

from pydantic import BaseModel

from src.application.services.authoring.structured_llm import generate_structured
from src.application.services.calabaza.banco import Movimiento, banco, necesita
from src.application.services.calabaza.config import texto
from src.application.services.calabaza.estado import Estado, Frase, huella
from src.domain.exceptions import (
    LLMResponseError,
    LLMStructuredOutputError,
    LLMUnavailableError,
)
from src.domain.interfaces import LLMProvider

ROLE = "guion"
PLANOS = ("medio", "cerca")


class _Eleccion(BaseModel):
    frase: int
    movimiento: str
    palabra: str


class _Salida(BaseModel):
    frases: list[_Eleccion]


def plano_de(i: int, total: int, cual: str) -> str:
    """El encuadre de la frase `i` (desde 0), alternado. El intro empieza de lejos; el outro
    termina de lejos: después vienen los ojos que se apagan, de cerca, y si no el corte salta
    (Spec-920)."""
    return PLANOS[(total - 1 - i if cual == "outro" else i) % 2]


def va_en(m: Movimiento, plano: str) -> bool:
    """De lejos entra todo lo que arranca con la mano en el pecho; de cerca, solo lo pensado así."""
    return m.plano == plano or (plano == "medio" and m.pose == "quieto_cerca")


def posibles(plano: str, dura: float) -> list[str]:
    return [k for k, m in banco().movimientos.items() if va_en(m, plano) and necesita(m) <= dura]


def _llano(p: str) -> str:
    s = unicodedata.normalize("NFD", p.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in s if unicodedata.category(c) != "Mn"))


def segundo_de(palabra: str, dichas: list[tuple[str, float, float]]) -> tuple[str, float]:
    """Cuándo se dice la palabra fuerte. Si no está, la más larga: suele ser la que pesa."""
    if not dichas:
        return "", 0.0
    buscada = _llano(palabra.split()[-1]) if palabra.split() else ""
    d = next((x for x in dichas if buscada and _llano(x[0]) == buscada), None)
    d = d or max(dichas, key=lambda x: len(_llano(x[0])))
    return d[0].strip(' ,.;:…¿?¡!«»"'), round(d[1], 2)


def _uso(i: int, total: int, cual: str, frase: str) -> str:
    """Para el plan de respaldo: qué hace la frase en el video."""
    if i == 0:
        return "saludar" if cual == "intro" else "contar"
    if i == total - 1:
        return "presentar" if cual == "intro" else "despedirse"
    return "preguntar" if "?" in frase else "contar"


def _respaldo(i: int, f: Frase, frases: list[Frase], cual: str, usados: set[str]) -> str:
    todos = posibles(plano_de(i, len(frases), cual), f.dura) or ["mirada"]
    libres = [k for k in todos if k not in usados] or todos
    uso = _uso(i, len(frases), cual, f.texto)
    del_uso = [k for k in libres if banco().movimientos[k].uso == uso]
    grupo = del_uso or libres
    return grupo[int(huella(f.texto), 16) % len(grupo)]


def _pedido(cual: str, frases: list[Frase], faltan: list[int], evitar: set[str]) -> str:
    m = banco().movimientos
    ficha = "\n".join(f"- {k} ({x.uso}): {x.nombre}" for k, x in m.items())
    lineas = []
    for i, f in enumerate(frases):
        if i in faltan:
            pueden = ", ".join(posibles(plano_de(i, len(frases), cual), f.dura)) or "mirada"
            lineas.append(texto("movimientos_frase", n=i + 1, frase=f.texto, pueden=pueden))
        else:
            lineas.append(
                texto("movimientos_ya", n=i + 1, frase=f.texto, movimiento=f.movimiento or "")
            )
    return texto(
        "movimientos_usuario",
        cual=cual,
        fichas=ficha,
        frases="\n".join(lineas),
        evitar=", ".join(sorted(evitar)) or "-",
    )


async def elegir(
    estado: Estado, cual: str, llm: LLMProvider | None, evitar: set[str] | None = None
) -> None:
    """Completa `estado.frases`: cada una con su movimiento y el segundo de su palabra fuerte.
    Lo que ya estaba elegido se respeta mientras siga sirviendo en su lugar."""
    frases = estado.frases
    usados: set[str] = set()
    faltan = []
    for i, f in enumerate(frases):
        if f.movimiento and f.movimiento in [
            *posibles(plano_de(i, len(frases), cual), f.dura),
            "mirada",
        ]:
            usados.add(f.movimiento)  # aunque esté repetido: lo decidió Lucas
        else:
            f.movimiento = None
            faltan.append(i)
    if not faltan:
        return
    propuestas: dict[int, _Eleccion] = {}
    if llm is not None:
        try:
            r, _ = await generate_structured(
                llm,
                role=ROLE,
                prompt=_pedido(cual, frases, faltan, evitar or set()),
                system_prompt=texto("movimientos_sistema"),
                output=_Salida,
            )
            propuestas = {e.frase - 1: e for e in r.frases}
        except (LLMUnavailableError, LLMStructuredOutputError, LLMResponseError):
            pass  # el respaldo de abajo elige por el uso
    for i in faltan:
        f, p = frases[i], propuestas.get(i)
        clave = p.movimiento.strip() if p else ""
        if clave in usados or clave not in posibles(plano_de(i, len(frases), cual), f.dura):
            clave = _respaldo(i, f, frases, cual, usados | (evitar or set()))
        f.movimiento = clave
        f.palabra, f.segundo = segundo_de(p.palabra if p else "", f.dichas)
        usados.add(clave)
