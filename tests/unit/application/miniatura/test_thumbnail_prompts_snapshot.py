"""Spec-790 T3.3 y Spec-890: snapshot de los prompts de la miniatura (sin LLM ni GPU).

Lo que lee la IA (los textos, el lugar, nombrar y elegir lo que tapa), el pedido de la foto con
cada luz y los prompts de la figura. Para regenerarlo a propósito:
    SNAPSHOT_UPDATE=1 uv run pytest tests/unit/application/miniatura/test_thumbnail_prompts_snapshot.py
"""

import json
import os
import re
from pathlib import Path

from src.application.services.miniatura import textos
from src.application.services.miniatura.arte import arte, prompt, texto
from src.domain.thumbnail import ImageTexts, ThumbnailInput

SNAPSHOT = Path(__file__).parents[3] / "fixtures" / "snapshots" / "thumbnail_prompts.json"
_INPUT = ThumbnailInput(
    figure_description=(
        "Un conejo altísimo y flaco, con orejas largas, ojos amarillos que brillan y "
        "garras. Que resalte del fondo y parezca hiperrealista."
    ),
    place_description="Un bosque de noche con plantas y pasto.",
    figure_action="Se asoma detrás de un árbol, agarrado de la corteza.",
)
_TXT = ImageTexts(
    personaje="A very tall thin rabbit with long ears, glowing yellow eyes and claws.",
    accion="Peeking out from behind a tree trunk, gripping the bark.",
    lugar="Seen from ground level in a forest, with tall trunks and grass, more trees behind.",
    cosas=["tree trunk", "grass"],
    tapan=[1],
)


def _prompts() -> dict:
    a = arte()
    return {
        "ia_sistema": texto("ia_sistema"),
        "ia_pedido": textos.pedido(_INPUT),
        "ia_lugar": texto("ia_lugar", lugar=_INPUT.place_description),
        "ia_nombrar": texto("ia_nombrar", lugar=_INPUT.place_description),
        "ia_elegir_tapa": texto(
            "ia_elegir_tapa",
            cosas="1: tree trunk; 2: grass",
            como_es=_INPUT.figure_description,
            accion=_INPUT.figure_action,
            lugar=_INPUT.place_description,
        ),
        "ia_escena": texto("ia_escena"),
        "ia_escena_pedido": textos.pedido_de_escena(_INPUT, "La luna.", "Un conejo ronda la casa."),
        **{
            f"foto_{k}": textos.pedido_de_foto(_TXT, luz.pedido, "A still cold night.")
            for k, luz in a.luces.items()
        },
        **{
            f"libre_{k}": textos.pedido_de_libre(
                _TXT, luz.pedido, luz.fondo, "A still cold night.", a.libres["libre_1"].encuadre
            )
            for k, luz in a.luces.items()
        },
        "toma": textos.pedido_de_toma(
            _TXT, a.luces["luna"].pedido, "A still cold night.", "Seen from the floor."
        ),
        "clara": texto("foto_clara"),
        "personaje": prompt("personaje", _TXT.personaje),
        "fotografiar_personaje": prompt("fotografiar_personaje", _TXT.personaje),
    }


def test_snapshot_de_los_prompts_de_la_miniatura():
    prompts = _prompts()
    if os.environ.get("SNAPSHOT_UPDATE"):
        SNAPSHOT.write_text(json.dumps(prompts, ensure_ascii=False, indent=2) + "\n", "utf-8")
    assert prompts == json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def test_la_ia_recibe_sus_tres_textos():
    p = _prompts()
    for t in (_INPUT.figure_description, _INPUT.place_description, _INPUT.figure_action):
        assert t in p["ia_pedido"]
    for t in (_INPUT.figure_description, _INPUT.figure_action, "1: tree trunk"):
        assert t in p["ia_elegir_tapa"]  # elige con «Cómo es» y «Qué está haciendo»
    for t in (_INPUT.figure_action, "La luna.", "Un conejo ronda la casa."):
        assert t in p["ia_escena_pedido"]
    for seccion in ("bocetos", "personaje:", "accion:", "positivo"):
        assert seccion in p["ia_sistema"], seccion


def test_la_foto_no_trae_niebla_ni_huecos_y_cada_luz_es_otra():
    p = _prompts()
    fotos = [v for k, v in p.items() if k.startswith("foto_")]
    assert len(set(fotos)) == 4
    for f in fotos:
        assert "{" not in f
        assert not re.search(r"\b(fog|mist|haze)\b", f, re.I)
        assert _TXT.lugar in f and _TXT.accion in f and _TXT.personaje in f


def test_lo_que_cargo_la_autora_llega_a_todas_las_fotos():
    """Spec-960 D14: qué hace, cómo es, qué la tapa y la luz que eligió, en su dibujo y en las
    libres; sin nada que la tape, la sección no va."""
    p = _prompts()
    for k, luz in arte().luces.items():
        for f in (p[f"foto_{k}"], p[f"libre_{k}"]):
            for t in (_TXT.accion, _TXT.personaje, _TXT.lugar, luz.pedido, "tree trunk drawn in"):
                assert t in f, (k, t)
            assert "{" not in f
    assert "grass drawn" not in p["foto_luna"]
    libre = textos.que_la_tapa(_TXT.model_copy(update={"tapan": []}))
    assert libre == ""
