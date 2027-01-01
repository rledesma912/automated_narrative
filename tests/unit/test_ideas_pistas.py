"""Spec-980 §4: las pistas de una idea, sin IA. Textos inventados para el test."""

import ast
from pathlib import Path

from src.application.services.ideas.config import ideas_config
from src.application.services.ideas.pistas import (
    Texto,
    comienzo,
    muy_usado,
    palabras,
    parecidas,
)

HISTORIAS = [
    Texto("historia", "h1", "El sereno", "Un sepulturero cuida el cementerio y cava una tumba."),
    Texto("historia", "h2", "La ruta", "Un camionero maneja de noche por una ruta vacía."),
    Texto("historia", "h3", "El pozo", "Dos hermanos escuchan una voz en el pozo del campo."),
    Texto("idea", "i1", "Un faro", "El farero de una isla prende la luz y alguien contesta."),
]


def test_encuentra_la_parecida_y_dice_que_comparten():
    [p] = parecidas("Una sepulturera cava tumbas en un cementerio de noche", HISTORIAS)
    assert (p.tipo, p.id, p.titulo) == ("historia", "h1", "El sereno")
    assert {"sepulturera", "cementerio", "tumbas"} <= set(p.palabras)


def test_sin_bastantes_palabras_en_comun_no_dice_nada():
    assert parecidas("Un cementerio de autos en la ciudad vieja", HISTORIAS) == []
    assert parecidas("Una voz", HISTORIAS) == []
    assert parecidas("Una sepulturera cava tumbas en un cementerio", []) == []


def test_una_palabra_que_esta_en_todas_no_hace_parecidas():
    otras = [Texto("historia", str(n), "", f"bosque criatura cabaña distinto{n}") for n in range(8)]
    assert parecidas("bosque criatura cabaña linterna", otras) == []


def test_plural_genero_y_tildes_son_la_misma_palabra():
    assert set(palabras("árboles")) == set(palabras("ARBOL"))
    assert set(palabras("muertas")) == set(palabras("muerto"))
    assert palabras("porque también una cosa") == {}


def test_lo_muy_usado_sale_de_la_lista_de_siempre():
    assert muy_usado("Encuentran huellas enormes en el barro")
    assert muy_usado("Un ascensor baja un piso de más") == []


def test_el_comienzo_nombra_la_idea_sin_cortar_palabras():
    assert comienzo("Un faro sin farero. Pero la luz anda.") == "Un faro sin farero"
    largo = comienzo("palabra " * 40)
    assert len(largo) <= 80 and largo.endswith("palabra…")
    assert len(comienzo("x" * 300)) <= 80


def test_la_config_trae_las_preguntas_y_los_tres_niveles():
    cfg = ideas_config()
    assert [p.id for p in cfg.preguntas] == ["quien", "raro", "miedo", "distinta"]
    assert [n.id for n in cfg.niveles] == ["ya", "algo", "verde"]


def test_ideas_no_usa_ninguna_ia():
    """D1: nada de «Ideas» importa un proveedor, un job ni una fábrica de IA."""
    raiz = Path(__file__).resolve().parents[2] / "src"
    archivos = [
        *(raiz / "application/services/ideas").glob("*.py"),
        raiz / "domain/idea.py",
        raiz / "presentation/routers/ideas_router.py",
        raiz / "infrastructure/database/repositories/idea_repository.py",
    ]
    prohibido = ("llm", "factories", "job", "runtime", "adapters")
    for archivo in archivos:
        for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
            if isinstance(nodo, ast.ImportFrom | ast.Import):
                nombres = [a.name for a in nodo.names] + [getattr(nodo, "module", "") or ""]
                for n in nombres:
                    assert not any(x in n.lower() for x in prohibido), f"{archivo.name}: {n}"
