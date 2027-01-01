"""Una idea de «Ideas», el anotador de las autoras (Spec-980). Sin IA."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Nivel = Literal["ya", "algo", "verde"]
NIVEL_NUEVA: Nivel = "verde"


class Idea(BaseModel):
    id: str
    texto: str
    respuestas: dict[str, str] = {}  # por id de pregunta (config/ideas.yaml)
    sinopsis: str = ""
    nivel: Nivel = NIVEL_NUEVA
    orden: int = 0
    story_id: str | None = None  # la historia que salió de la idea
    story_title: str | None = None
    created_at: datetime
    updated_at: datetime
