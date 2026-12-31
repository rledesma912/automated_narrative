"""Respuestas JSON del LLM simulado para los roles del asistente (Spec-530).

Coherentes con el esquema que pide cada rol, para que los tests de la API y los
E2E recorran el flujo completo sin un modelo real.
"""

import re


def mock_structured(role: str | None, schema: dict, prompt: str = "") -> dict:
    if role == "miniatura" and "ficha" in schema.get("properties", {}):  # Spec-970: la escena
        return {
            "entendi": "La criatura entra por la ventana y la vemos desde la cama.",
            "miedo": "Que ya está adentro.",
            "accion": "It stands at the right and looks at us; its two hands are visible.",
            "lugar": "A forest seen from the ground, with rough trunks and tall grass.",
            "ficha": {
                "como": "suelta",
                "tapa": "",
                "tapa_vertical": False,
                "lado": "der",
                "distancia": "cerca",
                "cabeza": ["head"],
                "mano": "hand",
                "brazo": "",
                "manos": 2,
                "sombra": False,
                "niebla": False,
                "libre": "",
            },
            "avisos": [{"tipo": "luz", "texto": "La vela no está dibujada. Sale sin vela."}],
        }
    if role == "guion" and "frases" in schema.get("properties", {}):
        # Spec-910: el primer movimiento libre que puede llevar cada frase, en su última palabra.
        usados: set[str] = set()
        frases = []
        for n, frase, pueden in re.findall(r"^(\d+)\. «(.*)» — puede llevar: (.*)$", prompt, re.M):
            libres = [m for m in pueden.split(", ") if m not in usados] or pueden.split(", ")
            usados.add(libres[0])
            frases.append({"frase": int(n), "movimiento": libres[0], "palabra": frase.split()[-1]})
        return {"frases": frases}
    if role == "consultor" and "forma" in schema.get("properties", {}):
        # Spec-670: sugerir la forma (la primera que no es la de siempre).
        formas = schema["properties"]["forma"].get("enum", [])
        return {
            "forma": formas[1] if len(formas) > 1 else formas[0],
            "motivo": "Por cómo es tu idea.",
            "arco": "",
        }
    if role == "consultor" and "cuenta_final" in schema.get("properties", {}):
        # Spec-690: el final empieza en la última oración de la idea.
        idea = prompt.split("LA IDEA:", 1)[-1].split("\n\nDevolvé:", 1)[0].strip()
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", idea) if s.strip()]
        return {"cuenta_final": bool(sentences), "inicio": sentences[-1] if sentences else ""}
    if role == "revisor":
        # Spec-700: la primera respuesta ya no coincide con la idea nueva; las demás, sí.
        # Cita la primera oración que se agregó o cambió (si no, el Revisor no marca).
        revision = schema.get("$defs", {}).get("RevisionRespuesta", {})
        agregado = prompt.split("Se agregó o se cambió:\n", 1)[-1].split("\n", 1)[0]
        cambio = agregado.removeprefix("- ").strip()
        return {
            "revisiones": [
                {
                    "criterio": c,
                    "coincide": i > 0,
                    "cambio": "" if i else cambio,
                    "motivo": "" if i else "Ahora tu idea dice otra cosa.",
                }
                for i, c in enumerate(_choices(revision.get("properties", {}).get("criterio", {})))
            ]
        }
    if role == "consultor":
        return {"evaluaciones": [_evaluation(i, c) for i, c in enumerate(_criteria(schema))]}
    if role == "planificador":
        total = _planned_acts(prompt)
        return {
            "actos": [_act(n, total) for n in range(1, total + 1)],
            # Spec-730: la IA suma a alguien con un para qué (aparece en el acto 2).
            "personajes_nuevos": [
                {
                    "nombre": "Don Ramón",
                    "quien_es": "el sereno de la terminal",
                    "para_que": "le advierte que no se detenga",
                }
            ],
        }
    if role == "verificador":
        return {
            "decisiones": [],
            "avisos": [{"acto": 2, "aviso": "El encuentro del acto 2 repite el del acto 1."}],
        }
    if role == "journal" and "motivos_usados" in schema.get("properties", {}):
        return {
            "hechos": "Pasó lo del acto.",
            "estado": "Sigue en la ruta.",
            "cuerpo": "Un raspón en la mano izquierda.",
            "asi_es": ["silba cuando está nervioso"],
            "motivos_usados": ["un motivo de ejemplo"],
        }
    if role == "guion":
        return _video_script(prompt)
    return _from_schema(schema, schema)


def _video_script(prompt: str) -> dict:
    """Spec-610: un paquete válido para el relato del prompt (lee «ACTO N» y «[n] …»)."""
    acts: dict[int, int] = {}
    current = 0
    for line in prompt.splitlines():
        if m := re.match(r"ACTO (\d+) ", line):
            current = int(m.group(1))
            acts[current] = 0
        elif current and re.match(r"\[(\d+)\] ", line):
            acts[current] += 1
    bloques, momentos = [], []
    # Momentos de a `grupo` párrafos (sin pasar de un acto a otro), según los que pide
    # el prompt («entre N y M momentos»: Spec-650/750, cada largo tiene los suyos).
    pedidos = re.search(r"entre (\d+) y (\d+) momentos", prompt)
    total = sum(acts.values())
    grupo = max(1, total // int(pedidos.group(1))) if pedidos else max(1, -(-total // 10))
    for acto, total in acts.items():
        for n in range(1, total + 1):
            bloques.append(
                {
                    "acto": acto,
                    "desde": n,
                    "hasta": n,
                    "indicacion": f"Tranquilo, bloque {n} del acto {acto}.",
                    "enfasis": [],
                    "pausa": "larga" if n == total else "corta",
                }
            )
        for desde in range(1, total + 1, grupo):
            momentos.append(
                {
                    "acto": acto,
                    "desde": desde,
                    "hasta": min(desde + grupo - 1, total),
                    "fuerte": acto == 3 and desde == 1,
                    "que_se_ve": f"Un camino de noche (acto {acto})",
                    "lugar": f"camino {acto}",
                    "prompt_imagen": "An empty dirt road at night under a cold moon, 16:9",
                    "prompt_movimiento": "Slow push-in; thin mist drifts across the road.",
                    "transicion": "Corte",
                    "sonido": "Viento entre los árboles",
                }
            )
    return {
        "narra": "hombre",
        "bloques": bloques,
        "momentos": momentos,
        "intro": " ".join(["Bienvenidos otra vez a mi cripta, pónganse cómodos."] * 4),
        "outro_publico": " ".join(["Conozco a algunos de ustedes y no me quedaría ahí."] * 5)
        + " Buenas noches.",
        "outro_consejo": " ".join(["Un consejo: si golpean la puerta, no abran nunca."] * 5)
        + " Buenas noches.",
    }


def _criteria(schema: dict) -> list[str]:
    evaluation = schema.get("$defs", {}).get("EvaluacionCriterio", {})
    return _choices(evaluation.get("properties", {}).get("criterio", {}))


def _choices(prop: dict) -> list[str]:
    """Los valores de un `Literal`: con uno solo, Pydantic lo escribe como `const`."""
    return prop.get("enum") or ([prop["const"]] if "const" in prop else [])


def _evaluation(i: int, criterion: str) -> dict:
    if i == len(_ANSWERS):  # a partir del quinto, cumple
        return {
            "criterio": criterion,
            "estado": "cumple",
            "pregunta": "",
            "opciones": [],
            "motivo": "",
        }
    return {
        "criterio": criterion,
        "estado": "falta" if i % 2 == 0 else "parcial",
        "pregunta": f"¿Pregunta de ejemplo sobre {criterion}?",
        "opciones": [f"{a} ({criterion})" for a in _ANSWERS],
        "motivo": "",
    }


_ANSWERS = ("Primera opción", "Segunda opción", "Tercera opción", "Cuarta")


def _planned_acts(prompt: str) -> int:
    """Spec-650: tantos actos como lista el prompt del Planificador («N. Nombre (intensidad
    …)»); sin prompt, los de la estructura larga."""
    listed = re.findall(r"^(\d+)\. .+\(intensidad ", prompt, re.M)
    if listed:
        return max(int(n) for n in listed)
    from src.application.services.beat_spec_repository import BeatSpecRepository

    return BeatSpecRepository().estructura().num_actos


def _act(n: int, total: int) -> dict:
    return {
        "numero": n,
        "como_llega": "" if n == 1 else f"Esa misma noche, después del acto {n - 1}, sigue",
        "objetivo": f"Objetivo del acto {n}",
        # Spec-710: cada hecho con su lugar (el segundo, donde el primero).
        "hechos": [
            {"texto": f"Hecho {n}.1 de ejemplo", "lugar": "Escenario de ejemplo"},
            {"texto": f"Hecho {n}.2 de ejemplo", "lugar": "Escenario de ejemplo"},
        ],
        "cambio_de": f"Estado al empezar el acto {n}",
        "cambio_a": f"Estado al terminar el acto {n}",
        "en_escena": ["Don Ramón"] if n == 2 else [],
        "se_guarda": "" if n == total else f"Algo que se revela después del acto {n}",
        "se_revela_en": 0 if n == total else n + 1,
        "siembra": [],
        "retoma": [],
        "decisiones": [],
    }


def _from_schema(node: dict, root: dict):
    """Instancia mínima de un esquema cualquiera (roles sin respuesta propia)."""
    if "$ref" in node:
        return _from_schema(root["$defs"][node["$ref"].rsplit("/", 1)[-1]], root)
    if "enum" in node:
        return node["enum"][0]
    kind = node.get("type")
    if kind == "object":
        return {k: _from_schema(v, root) for k, v in node.get("properties", {}).items()}
    if kind == "array":
        return []
    if kind in ("integer", "number"):
        return 1
    if kind == "boolean":
        return False
    return "Ejemplo"
