"""Lo que se configura de «Ideas» (`config/ideas.yaml`, Spec-980)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import get_args

import yaml
from pydantic import BaseModel, model_validator

from src.domain.idea import Nivel

_FILE = Path(__file__).resolve().parents[4] / "config" / "ideas.yaml"


class Pregunta(BaseModel):
    id: str
    texto: str


class NivelDeIdea(BaseModel):
    id: Nivel
    nombre: str


class Topes(BaseModel):
    texto: int
    respuesta: int


class Parecido(BaseModel):
    minimo_palabras: int
    minimo_parte: float
    muy_comun: float
    maximo: int
    muestra: int


class IdeasConfig(BaseModel):
    preguntas: list[Pregunta]
    niveles: list[NivelDeIdea]
    topes: Topes
    parecido: Parecido
    palabras_vacias: str

    @model_validator(mode="after")
    def _completa(self) -> IdeasConfig:
        ids = [p.id for p in self.preguntas]
        if len(ids) != len(set(ids)):
            raise ValueError(f"{_FILE.name}: hay preguntas con el mismo id")
        if sorted(n.id for n in self.niveles) != sorted(get_args(Nivel)):
            raise ValueError(f"{_FILE.name}: los niveles tienen que ser {get_args(Nivel)}")
        return self


@lru_cache
def ideas_config() -> IdeasConfig:
    return IdeasConfig.model_validate(yaml.safe_load(_FILE.read_text(encoding="utf-8")))
