"""Spec-840 S10: ¿gemma4 señala bien dónde está cada cosa del boceto? Solo texto, sin imágenes."""

import asyncio
from pathlib import Path

from pydantic import BaseModel

from src.application.services.authoring.structured_llm import generate_structured
from src.application.services.miniatura.textos import boceto_para_la_ia
from src.infrastructure.factories import LLMFactory

D = Path("data/dev/miniaturas/7c1518a2-4091-467a-8837-5b645e00000d/bocetos/escenario.png")
P = Path(__file__).parent / "prompts" / "ubicar_cosas.md"


class Cosa(BaseModel):
    cosa: str
    caja: list[int]


class Salida(BaseModel):
    cosas: list[Cosa]


async def main() -> None:
    llm = LLMFactory.get_provider()
    lugar = "La habitación de una vivienda rural, aislada de la modernidad. Por la ventana se ve un monte extenso."
    for n in range(4):
        r, _ = await generate_structured(
            llm, role="miniatura", prompt=P.read_text().format(lugar=lugar), system_prompt="",
            output=Salida, images=[boceto_para_la_ia(D)],
        )  # fmt: skip
        print("##", n)
        for c in r.cosas:
            print("  ", c.caja, c.cosa)


asyncio.run(main())
