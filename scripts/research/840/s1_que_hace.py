"""Spec-840 S1 (T2): «¿Qué está haciendo?» → la IA (rol `miniatura`) escribe los textos y los
prompts de las dos tomas fieles, con los borradores de `prompts/` (no toca `config/`).

El input es el de Yael con la acción y el lugar corregido (D6: el marco de la derecha es un
cuadro). Escribe `salidas/s1/textos.json` y un prompt por toma (`salidas/s1/<toma>.txt`), que
después usa `s0_como_la_dibujaste.py` con `PROMPT=`.

Uso: set -a; . ./.env; set +a; PYTHONPATH=. uv run python scripts/research/840/s1_que_hace.py
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from pydantic import BaseModel, create_model

from src.application.services.authoring.structured_llm import generate_structured
from src.application.services.miniatura import arte as arte_mod
from src.application.services.miniatura import textos as t_
from src.infrastructure.factories import LLMFactory

AQUI = Path(__file__).parent
BORRADORES = AQUI / "prompts"
SALIDA = AQUI / "salidas" / "s1"
CARPETA = Path("data/dev/miniaturas/7c1518a2-4091-467a-8837-5b645e00000d")
TOMAS = ["fiel", "fiel_foto"]

ACCION = (
    "Está entrando por la ventana de la izquierda: asoma la cabeza, el pecho y los brazos, "
    "las garras cuelgan adentro sobre la pared. Las piernas quedan afuera."
)
LUGAR = (
    "La habitación de una vivienda rural, aislada de la modernidad. Por la ventana de la "
    "izquierda se ve un monte extenso. En la pared de la derecha hay un cuadro grande de un "
    "paisaje con cerros."
)

_original = arte_mod._plantilla_prompt


def _con_borradores(paso: str) -> str:
    """Los borradores de la 840 primero; lo demás, de `config/miniatura/prompts/`."""
    p = BORRADORES / f"{paso}.md"
    return p.read_text(encoding="utf-8").strip() if p.exists() else _original(paso)


arte_mod._plantilla_prompt = _con_borradores
texto = arte_mod.texto


class _Salida(BaseModel):
    personaje: str
    escenario: str
    relacion: str
    a_medio_ver: str


class _Foto(BaseModel):
    prompt: str
    luz: str


async def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    datos = json.loads((AQUI / "respaldo_tanda1.json").read_text(encoding="utf-8"))
    personaje = datos["input"]["figure_description"]
    llm = LLMFactory.get_provider()
    bocetos = [CARPETA / "bocetos" / "personaje.png", CARPETA / "bocetos" / "escenario.png"]
    imgs = [t_.boceto_para_la_ia(b) for b in bocetos]

    t0 = time.monotonic()
    r, _ = await generate_structured(
        llm,
        role=t_.ROLE,
        prompt=texto("ia_pedido", personaje=personaje, accion=ACCION, lugar=LUGAR),
        system_prompt=texto("ia_sistema"),
        output=_Salida,
        images=imgs,
    )
    seg_textos = round(time.monotonic() - t0, 1)

    refs = t_.referencias(arte_mod.CONFIG / "referencias")
    salida = create_model("_Tomas", **{k: (_Foto, ...) for k in TOMAS})
    t0 = time.monotonic()
    f, _ = await generate_structured(
        llm,
        role=t_.ROLE,
        prompt=texto(
            "ia_foto_pedido",
            personaje=personaje,
            accion=ACCION,
            lugar=LUGAR,
            relacion=r.relacion or "-",
            plantillas=", ".join(TOMAS),
        ),
        system_prompt=texto("ia_foto_sistema"),
        output=salida,
        images=[t_.boceto_para_la_ia(p) for p in [*bocetos, *refs]],
    )
    seg_fotos = round(time.monotonic() - t0, 1)
    a = arte_mod.arte()
    out = {
        "accion": ACCION,
        "lugar": LUGAR,
        "textos": r.model_dump(),
        "segundos": {"textos": seg_textos, "fotos": seg_fotos},
        "tomas": {},
    }
    for k in TOMAS:
        foto = getattr(f, k)
        p = " ".join(foto.prompt.split())
        (SALIDA / f"{k}.txt").write_text(p, encoding="utf-8")
        out["tomas"][k] = {"prompt": p, "luz": foto.luz, "se_dibujan": t_.se_dibujan(p, LUGAR, a)}
    (SALIDA / "textos.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
