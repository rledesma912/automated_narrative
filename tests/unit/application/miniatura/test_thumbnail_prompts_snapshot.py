"""Spec-790 T3.3 y Spec-970: snapshot de los prompts de la miniatura (sin LLM ni GPU).

Lo que lee la IA (la figura y la escena), el pedido de la foto con cada luz (con su dibujo y con el
muñeco) y los prompts de la figura. Para regenerarlo a propósito:
    SNAPSHOT_UPDATE=1 uv run pytest tests/unit/application/miniatura/test_thumbnail_prompts_snapshot.py
"""

import json
import os
from pathlib import Path

from src.application.services.miniatura import textos
from src.application.services.miniatura.arte import arte, prompt, texto
from src.domain.thumbnail import Ficha, ImageTexts, Scene, ThumbnailInput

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
    personaje="A very tall thin rabbit with long ears, glowing yellow eyes and claws."
)
_ESCENA = Scene(
    accion="It peers out from behind a tree trunk; one single hand grips the bark.",
    lugar="Seen from ground level in a forest, with tall trunks and grass, more trees behind.",
)
_CON_TODO = _ESCENA.model_copy(update={"ficha": Ficha(como="abertura", sombra=True, niebla=True)})


def _prompts() -> dict:
    a = arte()
    return {
        "ia_personaje": texto("ia_personaje"),
        "ia_escena": texto("ia_escena"),
        "ia_escena_pedido": textos.pedido_de_escena(_INPUT, "La luna.", "Un conejo ronda la casa."),
        **{
            f"foto_{camino}_{k}": textos.pedido_de_foto(_TXT, _ESCENA, luz.pedido, camino)
            for camino in ("dibujo", "muneco")
            for k, luz in a.luces.items()
        },
        "foto_con_sombra_y_niebla": textos.pedido_de_foto(_TXT, _CON_TODO, a.luz_de_tela, "dibujo"),
        "clara": texto("foto_clara"),
        "personaje": prompt("personaje", _TXT.personaje),
        "fotografiar_personaje": prompt("fotografiar_personaje", _TXT.personaje),
    }


def test_snapshot_de_los_prompts_de_la_miniatura():
    prompts = _prompts()
    if os.environ.get("SNAPSHOT_UPDATE"):
        SNAPSHOT.write_text(json.dumps(prompts, ensure_ascii=False, indent=2) + "\n", "utf-8")
    assert prompts == json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def test_la_ia_recibe_lo_que_cargo_la_autora():
    p = _prompts()
    for t in (
        _INPUT.figure_description,
        _INPUT.place_description,
        _INPUT.figure_action,
        "La luna.",
        "sin marcar",
        "Un conejo ronda la casa.",
    ):
        assert t in p["ia_escena_pedido"]
    for seccion in ("Quién manda", "LA FICHA", "LOS AVISOS", "positivo"):
        assert seccion in p["ia_escena"], seccion
    assert "contalas siguiendo al brazo" in p["ia_personaje"]


def test_lo_que_leyo_la_ia_llega_a_todas_las_fotos():
    p = _prompts()
    fotos = {k: v for k, v in p.items() if k.startswith("foto_")}
    assert len(set(fotos.values())) == 9
    for k, f in fotos.items():
        for t in (_TXT.personaje, _ESCENA.accion, _ESCENA.lugar, "It is night"):
            assert t in f, (k, t)
        assert "{" not in f
        assert ("fog" in f) == (k == "foto_con_sombra_y_niebla")
