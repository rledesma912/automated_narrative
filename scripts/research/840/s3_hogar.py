"""Spec-840 S3: ¿«qué clase de lugar es» le da al cuarto su aire de hogar de campo?

A = el camino de hoy. B = la propuesta entera: la IA escribe «hogar», Python lo pega delante del
lugar y en cada prompt de foto y de «Parecida», y los dos pedidos del escenario son de interior.
Mismos textos, mismos prompts de base, misma pieza del personaje y misma semilla: lo único que
cambia es eso. (El prompt de la foto de cada «Parecida» lo escribe la IA mirando la escena que
salió en cada lado: eso no se puede igualar.) Trabaja en una copia; no toca la historia.

Uso: set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 PYTHONPATH=. \
       uv run python scripts/research/840/s3_hogar.py
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import time
from pathlib import Path
from unittest.mock import patch

from pydantic import BaseModel

from src.application.services.authoring.structured_llm import generate_structured
from src.application.services.miniatura import arnes as arnes_
from src.application.services.miniatura import textos as t_
from src.config import settings
from src.domain.thumbnail import Batch, ImageTexts, Thumbnail, ThumbnailInput
from src.infrastructure.adapters.comfy.client import ComfyClient
from src.infrastructure.adapters.ollama_adapter import descargar_modelo
from src.infrastructure.factories import LLMFactory

AQUI = Path(__file__).parent
SALIDA = AQUI / "salidas" / "s3"
ORIGEN = Path("data/dev/miniaturas/7c1518a2-4091-467a-8837-5b645e00000d/bocetos")
SEMILLA = 513292  # la de la tanda 7
ENTRADA = json.loads((AQUI / "respaldo_tanda1.json").read_text(encoding="utf-8"))["input"]
# El lugar y la acción con los que se hizo la comparación con GPT (S1).
LUGAR = (
    "La habitación de una vivienda rural, aislada de la modernidad. Por la ventana de la "
    "izquierda se ve un monte extenso. En la pared de la derecha hay un cuadro grande de un "
    "paisaje con cerros."
)
ACCION = (
    "Está entrando por la ventana de la izquierda: asoma la cabeza, el pecho y los brazos, "
    "las garras cuelgan adentro sobre la pared. Las piernas quedan afuera."
)
ENTRADA |= {"place_description": LUGAR, "figure_action": ACCION, "en_su_lugar": True}


class _Hogar(BaseModel):
    lugar: str
    materiales: str


class _Arnes(arnes_.Arnes):
    """El arnés de siempre con el hogar pegado en la foto de las «Parecida» (solo B)."""

    hogar = ""
    registro: dict

    async def prompt_de_parecida(self, thumb, txt, escena):
        p = await super().prompt_de_parecida(thumb, txt, escena)
        self.registro[escena.name] = p = f"{self.hogar} {p}".strip()
        return p

    async def fotos(self, thumb, txt):  # noqa: ARG002  los de A, ya escritos
        return txt.fotos

    async def textos(self, thumb):
        return thumb.texts


def prompt_interior(paso: str, descripcion: str = "") -> str:
    propio = AQUI / "prompts" / f"hogar_{paso}.md"
    if propio.exists():
        return propio.read_text(encoding="utf-8").strip().replace("{descripcion}", descripcion)
    return arnes_prompt(paso, descripcion)


arnes_prompt = arnes_.prompt


async def main() -> None:
    llm = LLMFactory.get_provider()
    modelo = settings.role_config("miniatura")["model"]

    async def liberar():
        await descargar_modelo(modelo)

    for lado in ("a", "b"):
        (SALIDA / lado).mkdir(parents=True, exist_ok=True)
        shutil.copytree(ORIGEN, SALIDA / lado / "bocetos", dirs_exist_ok=True)
    entrada = ThumbnailInput(**ENTRADA)
    base = Thumbnail(story_id="7c1518a2-4091-467a-8837-5b645e00000d", input=entrada)
    guardado = SALIDA / "textos.json"
    d = json.loads(guardado.read_text(encoding="utf-8")) if guardado.exists() else {}
    if "textos" in d:
        textos_a = ImageTexts(**d["textos"])
    else:
        arn = arnes_.Arnes(ComfyClient(), SALIDA / "a", llm=llm)
        textos_a = await arn.textos(base)
        await arn.fotos(base, textos_a)
    hogar = d.get("hogar", "")
    if not hogar:
        r, _ = await generate_structured(
            llm,
            role=t_.ROLE,
            prompt=f"CÓMO ES EL LUGAR:\n{LUGAR}",
            system_prompt=(AQUI / "prompts" / "hogar_sistema.md").read_text(encoding="utf-8"),
            output=_Hogar,
            images=[t_.boceto_para_la_ia(SALIDA / "a" / entrada.scene_sketch)],
        )
        hogar = " ".join(f"{r.lugar} {r.materiales}".split())
        guardado.write_text(
            json.dumps({"hogar": hogar, "textos": textos_a.model_dump()}, indent=1),
            encoding="utf-8",
        )
    print("HOGAR:", hogar, flush=True)
    if "--solo-texto" in sys.argv:
        return
    textos_b = textos_a.model_copy(
        update={
            "escenario": f"{hogar} {textos_a.escenario}",
            "fotos": {k: f"{hogar} {v}" for k, v in textos_a.fotos.items()},
        }
    )
    piezas_figura = None
    for lado, txt in (("a", textos_a), ("b", textos_b)):
        t0 = time.monotonic()
        thumb = base.model_copy(deep=True, update={"texts": txt, "parts": {}, "batches": []})
        if piezas_figura:  # la misma figura en los dos lados
            shutil.copytree(SALIDA / "a" / "piezas", SALIDA / lado / "piezas", dirs_exist_ok=True)
            thumb.parts = {"personaje": piezas_figura}
        arn = _Arnes(ComfyClient(), SALIDA / lado, llm=llm, liberar_llm=liberar)
        arn.registro, arn.hogar = {}, hogar if lado == "b" else ""
        cambio = prompt_interior if lado == "b" else arnes_prompt
        with (
            patch.object(arnes_, "prompt", cambio),
            patch.object(arnes_.random, "randint", lambda *_: SEMILLA),
        ):
            async for paso in arn.armar(thumb):
                print(lado, paso if not isinstance(paso, Batch) else "lista", flush=True)
        piezas_figura = thumb.parts["personaje"]
        (SALIDA / lado / "parecidas.json").write_text(json.dumps(arn.registro, indent=1))
        print(lado, round(time.monotonic() - t0), "s", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
