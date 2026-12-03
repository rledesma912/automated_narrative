"""Spec-840: ¿la IA local escribe lo mismo que GPT? Corre los textos del rol `miniatura` con el
código y los prompts de `config/` (no los borradores) para el perfil de `LLM_PROFILE`:

  1. `separar`: personaje, escenario, relación, acción y a_medio_ver;
  2. `prompts_de_foto` con la casilla: las tomas fieles y los pedidos de «Parecida»;
  3. la foto de cada «Parecida» mirando la escena de Qwen de S2d (`salidas/s2d/*_escena.png`).

Mismo input que S1 (la acción y el lugar corregido). Escribe `salidas/ia_<perfil>/textos.json`.

Uso: set -a; . ./.env; set +a; LLM_PROFILE=ollama-gemma3-12b PYTHONPATH=.:scripts/research/840 \
       uv run python scripts/research/840/comparar_ia.py
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from src.application.services.miniatura import textos as t_
from src.application.services.miniatura.arte import CONFIG
from src.application.services.miniatura.arte import arte as cargar_arte
from src.config import settings
from src.domain.thumbnail import ThumbnailInput
from src.infrastructure.factories import LLMFactory

AQUI = Path(__file__).parent
CARPETA = Path("data/dev/miniaturas/7c1518a2-4091-467a-8837-5b645e00000d")
ACCION = (
    "Está entrando por la ventana de la izquierda: asoma la cabeza, el pecho y los brazos, "
    "las garras cuelgan adentro sobre la pared. Las piernas quedan afuera."
)
LUGAR = (
    "La habitación de una vivienda rural, aislada de la modernidad. Por la ventana de la "
    "izquierda se ve un monte extenso. En la pared de la derecha hay un cuadro grande de un "
    "paisaje con cerros."
)


def _modelo_aparte() -> str | None:
    """MODELO_MINIATURA=qwen3-vl:8b cambia solo el modelo del rol `miniatura` (sin pensar)."""
    modelo = os.environ.get("MODELO_MINIATURA")
    if not modelo:
        return None
    original = settings.role_config

    def role_config(role: str) -> dict:
        cfg = dict(original(role))
        if role == "miniatura":
            cfg.update(model=modelo, think=False, num_ctx=16384, num_predict=8000)
        return cfg

    object.__setattr__(settings, "role_config", role_config)
    return modelo.replace(":", "-")


async def main() -> None:
    perfil = _modelo_aparte() or os.environ.get("LLM_PROFILE", "?")
    salida = AQUI / "salidas" / f"ia_{perfil}"
    salida.mkdir(parents=True, exist_ok=True)
    datos = json.loads((AQUI / "respaldo_tanda1.json").read_text(encoding="utf-8"))
    i = ThumbnailInput(
        figure_description=datos["input"]["figure_description"],
        place_description=LUGAR,
        figure_action=ACCION,
        en_su_lugar=True,
    )
    a = cargar_arte()
    llm = LLMFactory.get_provider()
    bocetos = [CARPETA / "bocetos" / "personaje.png", CARPETA / "bocetos" / "escenario.png"]
    refs = t_.referencias(CONFIG / "referencias")
    out: dict = {"perfil": perfil, "segundos": {}}

    t0 = time.monotonic()
    txt = await t_.separar(llm, i, "h", bocetos)
    out["segundos"]["textos"] = round(time.monotonic() - t0, 1)
    out["textos"] = txt.model_dump(exclude={"fotos", "fotos_hash", "input_hash"})

    reim = {c.reimaginar: c.variacion for c in a.composiciones.values() if c.reimaginar}
    t0 = time.monotonic()
    fotos = await t_.prompts_de_foto(
        llm, i, txt, bocetos, refs, a, claves=["fiel", "fiel_foto"], reimaginar=reim
    )
    out["segundos"]["fotos"] = round(time.monotonic() - t0, 1)
    out["fotos"] = fotos
    out[
        "fijos"
    ] = {  # si alguno quedó igual al fijo, la IA no lo escribió (o nombró algo que se dibuja)
        k: v == t_.foto_fija(txt, False) or v == t_.reimaginar_fijo(txt, reim.get(k[11:], ""))
        for k, v in fotos.items()
    }

    out["parecidas"] = {}
    for k in ("angulo_s1", "pose_s1"):
        escena = AQUI / "salidas" / "s2d" / f"{k}_escena.png"
        t0 = time.monotonic()
        r = await t_.prompts_de_foto(llm, i, txt, [bocetos[0], escena], refs, a, claves=["fiel"])
        out["parecidas"][k] = {"prompt": r["fiel"], "segundos": round(time.monotonic() - t0, 1)}
    (salida / "textos.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
