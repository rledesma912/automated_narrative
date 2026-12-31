"""En qué anda un intro o un outro y qué paso sigue (Spec-900 C1).

Un solo lugar lo decide y lo usan las tres pantallas («Videos», la historia y los pasos). Los
pasos: 1 lo que dice · 2 la voz · 3 las tomas · 4 el video. Sin I/O y sin textos: el rótulo de
cada clave lo pone la web."""

from typing import Literal

from pydantic import BaseModel

from src.application.services.calabaza import voz
from src.application.services.calabaza.estado import Estado
from src.domain.jobs import Job

Clave = Literal[
    "sin_texto", "sin_empezar", "faltan_tomas", "falta_elegir", "para_armar", "listo", "cambio"
]


class Situacion(BaseModel):
    clave: Clave
    paso: int  # el que sigue: ahí se abre la pantalla
    faltan: int = 0  # con `falta_elegir`, cuántas frases


def trabajo(job: Job | None) -> dict | None:
    """Qué se está haciendo en la historia, para decirlo en «Videos» y en la historia."""
    if job is None:
        return None
    return {
        "kind": job.kind.value,
        "cual": job.params.get("cual"),
        "paso": job.params.get("paso"),
    }


def situacion(
    estado: Estado, texto: str, titulo: str, *, por_tramo: int, intentos: int
) -> Situacion:
    if not texto.strip():
        return Situacion(clave="sin_texto", paso=1)
    if not voz.al_dia(estado, texto):
        return Situacion(clave="cambio" if estado.voz else "sin_empezar", paso=1)
    if estado.armado is not None and estado.armado.firma == estado.firma(titulo):
        return Situacion(clave="listo", paso=4)
    con_tomas = [t for t in estado.tramos if estado.candidatas(t, por_tramo)]
    if not con_tomas:
        return Situacion(clave="faltan_tomas", paso=2)
    if len(con_tomas) < len(estado.tramos) or estado.faltan_tomas(por_tramo, intentos):
        return Situacion(clave="faltan_tomas", paso=3)
    faltan = len(estado.faltan_elegir())
    if faltan:
        return Situacion(clave="falta_elegir", paso=3, faltan=faltan)
    return Situacion(clave="para_armar" if estado.armado is None else "cambio", paso=4)
