"""El banco de movimientos (Spec-910 P4): `config/calabaza/banco.yaml` y sus gestos.

Un movimiento es genérico: sus pasos se cuentan desde la palabra fuerte de la frase. `hojita` lo
acomoda a una frase concreta; lo que se alarga es la espera, nunca el gesto. Python puro.
"""

import json
from functools import lru_cache

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.application.services.calabaza.config import CONFIG

USOS = (
    "saludar",
    "contar",
    "advertir",
    "preguntar",
    "señalar al público",
    "remate",
    "presentar",
    "despedirse",
)
# Las imágenes de arranque que coinciden con el brazo del muñeco: con otra, LTX suma un dedo.
ARRANQUES = {"quieto": "pecho", "senala": "senala"}
TARDA = (
    1.25  # lo que tarda un gesto del brazo si no dice otra cosa: más rápido, LTX deshace la mano
)


class Paso(BaseModel):
    model_config = ConfigDict(extra="forbid")

    a: float
    gira: float | None = None
    asiente: float | None = None
    ladea: float | None = None
    mira: tuple[float, float] | None = None
    acerca: float | None = None
    brazo: str | None = None
    tarda: float = TARDA


class Movimiento(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uso: str
    nombre: str
    pose: str
    arranca: str
    gesto: str
    articula: bool = False
    pasos: list[Paso] = Field(min_length=1)
    cierre: list[Paso] = Field(default_factory=list)

    @property
    def plano(self) -> str:
        return self.pose.rsplit("_", 1)[1]


class Banco(BaseModel):
    movimientos: dict[str, Movimiento]
    gestos: dict[str, dict[str, dict]]  # base | articulado → gesto → el brazo

    def de(self, articula: bool) -> dict[str, dict]:
        return {**self.gestos["base"], **(self.gestos["articulado"] if articula else {})}

    @model_validator(mode="after")
    def _coherente(self) -> "Banco":
        errores = []
        for clave, m in self.movimientos.items():
            if m.uso not in USOS:
                errores.append(f"{clave}: uso «{m.uso}»")
            figura, _, plano = m.pose.rpartition("_")
            if plano not in ("cerca", "medio") or ARRANQUES.get(figura) != m.arranca:
                errores.append(f"{clave}: {m.pose}, {m.arranca}")
            usados = {m.arranca, *(p.brazo for p in [*m.pasos, *m.cierre] if p.brazo)}
            faltan = usados - set(self.de(m.articula))
            if faltan:
                errores.append(f"{clave}: gestos {sorted(faltan)}")
        if errores:
            raise ValueError("banco.yaml: " + "; ".join(errores))
        return self


@lru_cache
def banco() -> Banco:
    return Banco(
        movimientos=yaml.safe_load((CONFIG / "banco.yaml").read_text(encoding="utf-8"))[
            "movimientos"
        ],
        gestos=json.loads((CONFIG / "gestos.json").read_text(encoding="utf-8")),
    )


def _llegada(m: Movimiento) -> float:
    """Lo antes que puede caer el momento fuerte: el primer gesto necesita su tiempo."""
    primero = next((p for p in m.pasos if p.brazo), None)
    return max(0.0, primero.tarda - primero.a) + 0.1 if primero else 0.0


def _ultimo(m: Movimiento) -> float:
    """El último gesto del brazo, contado desde el momento fuerte."""
    return max((p.a for p in m.pasos if p.brazo), default=0.0)


def necesita(m: Movimiento) -> float:
    """La frase más corta en la que el movimiento llega a hacerse entero."""
    return round(_llegada(m) + _ultimo(m), 2)


def _cero(m: Movimiento, dura: float, palabra: float) -> float:
    """El segundo del momento fuerte: la palabra, corrido lo justo para que el gesto entre."""
    return max(min(palabra, dura - _ultimo(m)), _llegada(m))


def hojita(clave: str, dura: float, palabra: float, plano: str | None = None) -> dict:
    """Las indicaciones de una toma, con los segundos de su frase. `plano`: el encuadre, si no es
    el del movimiento."""
    m = banco().movimientos[clave]
    cero = _cero(m, dura, palabra)
    pasos = [
        {"a": 0.0, "gira": 0, "asiente": 0, "ladea": 0, "mira": (0, 0), "acerca": 0, "mano": 0}
        | {"brazo": m.arranca}
    ]
    for p in m.pasos:
        pasos.append(p.model_dump(exclude_none=True) | {"a": round(cero + p.a, 2)})
    for p in m.cierre:  # solo si queda tiempo después del último gesto
        t = round(dura + p.a, 2)
        if not p.brazo or t - p.tarda >= max(x["a"] for x in pasos if "brazo" in x):
            pasos.append(p.model_dump(exclude_none=True) | {"a": t})
    # Entre un gesto del brazo y el siguiente, la mano se queda donde está.
    brazos = sorted((x for x in pasos if "brazo" in x), key=lambda x: x["a"])
    for x, y in zip(brazos, brazos[1:], strict=False):
        espera = y["a"] - y["tarda"]
        if espera > x["a"] + 0.02:
            pasos.append({"a": round(espera, 2), "brazo": x["brazo"], "tarda": TARDA})
    pasos = [x for x in sorted(pasos, key=lambda x: x["a"]) if x["a"] <= dura + 0.3]
    usados = {x["brazo"] for x in pasos if "brazo" in x}
    gestos = banco().de(m.articula)
    return {
        "movimiento": clave,
        "pose": f"{m.pose.rsplit('_', 1)[0]}_{plano or m.plano}",
        "gesto": m.gesto,
        "articula": m.articula,
        "dura": dura,
        "indicaciones": pasos,
        "gestos": {g: gestos[g] for g in sorted(usados)},
    }
