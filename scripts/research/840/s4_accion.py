"""Spec-840 S4: en las «Parecida», ¿si Python copia la acción tal cual en el pedido a Qwen, la
criatura entra por la ventana? Solo el paso de Qwen, las mismas piezas (S3, lado A) y 3 semillas
por pedido: «gemma» = el que escribió la IA; «python» = la plantilla `reimaginar.md`.

Uso: set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 PYTHONPATH=. \
       uv run python scripts/research/840/s4_accion.py
"""

import asyncio
import json
from pathlib import Path

from src.application.services.miniatura.arte import arte, texto
from src.domain.thumbnail import ImageTexts
from src.infrastructure.adapters.comfy.client import ComfyClient

AQUI = Path(__file__).parent
S3, SALIDA = AQUI / "salidas" / "s3", AQUI / "salidas" / "s4"
SEMILLAS = (513295, 71, 2026)  # la primera es la de la tanda de S3


def pedido_python(t: ImageTexts, variacion: str) -> str:
    accion = t.accion[:1].lower() + t.accion[1:].rstrip(".")
    return texto(
        "reimaginar",
        accion=f"is {accion}",
        variacion=variacion,
        personaje=t.personaje,
        escenario=t.escenario,
    )


async def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    d = json.loads((S3 / "textos.json").read_text(encoding="utf-8"))
    t = ImageTexts(**d["textos"])
    comfy, out = ComfyClient(), {}
    variaciones = {c.reimaginar: c.variacion for c in arte().composiciones.values() if c.reimaginar}
    for v, variacion in variaciones.items():
        pedidos = {"gemma": t.fotos[f"reimaginar_{v}"], "python": pedido_python(t, variacion)}
        for quien, p in pedidos.items():
            out[f"{v}_{quien}"] = p
            for k, s in enumerate(SEMILLAS):
                s += v == "pose" and k == 0  # la tanda usó semilla + número de opción
                await comfy.correr(
                    "reimaginar_escena",
                    {"prompt": p, "semilla": s},
                    {
                        "escenario": S3 / "a/piezas/escenario.png",
                        "personaje": S3 / "a/tanda_1/personaje_ref.png",
                    },
                    SALIDA / f"{v}_{quien}_{k}.png",
                )
                print(v, quien, s, flush=True)
    (SALIDA / "pedidos.json").write_text(json.dumps(out, indent=1))
    await comfy.liberar()


if __name__ == "__main__":
    asyncio.run(main())
