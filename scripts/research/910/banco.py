"""Spec-910: el banco de movimientos. De un movimiento y una frase, la hojita de la toma."""
import json
from pathlib import Path

import yaml

AQUI = Path(__file__).parent
RAIZ = AQUI.parents[2]
MOVS = yaml.safe_load((AQUI / "banco.yaml").read_text())["movimientos"]
QUIETO = {"a": 0.0, "gira": 0, "asiente": 0, "ladea": 0, "mira": [0, 0], "acerca": 0, "mano": 0}


def hojita(nombre: str, tramo: int, palabra: float) -> dict:
    """`palabra`: el segundo de la palabra fuerte. Lo que se alarga es la espera, nunca el gesto."""
    m = MOVS[nombre]
    intro = next((RAIZ / "data/dev/calabaza").glob("*/intro"))
    dura = json.loads((intro / "estado.json").read_text())["tramos"][tramo - 1]["dura"]
    # El primer gesto necesita su tiempo: si la palabra cae muy temprano, el momento fuerte se corre.
    llega = max([i.get("tarda", 1.25) - i["a"] for i in m["pasos"][:1] if "brazo" in i] or [0])
    cero = max(palabra, llega + 0.1)
    inds = [{**QUIETO, "brazo": m["arranca"]}]
    for i in m["pasos"]:
        inds.append({**i, "a": round(cero + i["a"], 2)})
    for i in m.get("cierre", []):  # contado desde el final de la frase
        t = round(dura + i["a"], 2)
        if t - i.get("tarda", 1.25) >= max(x["a"] for x in inds if "brazo" in x) or "brazo" not in i:
            inds.append({**i, "a": t})
    # Entre un gesto del brazo y el siguiente, la mano se queda.
    brazos = sorted((i for i in inds if "brazo" in i), key=lambda i: i["a"])
    for x, y in zip(brazos, brazos[1:]):
        espera = y["a"] - y.get("tarda", 1.25)
        if espera > x["a"] + 0.02:
            inds.append({"a": round(espera, 2), "brazo": x["brazo"]})
    inds = [i for i in sorted(inds, key=lambda i: i["a"]) if i["a"] <= dura + 0.3]
    return {"nombre": nombre, "tramo": tramo, "pose": m["pose"], "gesto": m["gesto"], "articula": m.get("articula", False), "indicaciones": inds}
