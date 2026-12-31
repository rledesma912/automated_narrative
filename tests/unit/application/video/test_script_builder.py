"""Spec-610 T2.3: chequeos y armado del paquete, sin LLM."""

import random
import uuid

from src.application.services import narrative_acts
from src.application.services.video.config import video_config
from src.application.services.video.schema import BloqueIA, MomentoIA, PaqueteIA
from src.application.services.video.script_builder import VideoScriptBuilder, find_phrase

CONTENT = (
    "## Acto 1\n\nNunca se lo conté a nadie, ni a mi mujer.\n\nEsa noche venía manejando.\n\n"
    "## Acto 2\n\nBajé a mirar el motor.\n\nHabía siluetas entre los troncos.\n\nSubí al camión."
)
ACTS = narrative_acts.split(CONTENT)
INTRO = " ".join(["Bienvenidos a mi cripta, pónganse cómodos."] * 5)  # 30 palabras
OUTRO = " ".join(["Conozco a algunos de ustedes, no me quedaría."] * 6) + " Buenas noches."


def _builder() -> VideoScriptBuilder:
    return VideoScriptBuilder(video_config())


def _bloques() -> list[BloqueIA]:
    return [
        BloqueIA(
            acto=1, desde=1, hasta=2, indicacion="Tranquilo.", enfasis=["Nunca"], pausa="larga"
        ),
        BloqueIA(acto=2, desde=1, hasta=1, indicacion="Seco.", enfasis=[], pausa="corta"),
        BloqueIA(
            acto=2, desde=2, hasta=3, indicacion="Lento.", enfasis=["siluetas"], pausa="larga"
        ),
    ]


def _momento(acto, desde, hasta, **cambios) -> MomentoIA:
    datos = dict(
        acto=acto,
        desde=desde,
        hasta=hasta,
        fuerte=False,
        que_se_ve="La ruta",
        lugar="ruta",
        prompt_imagen="An empty road at night, no people, 16:9",
        prompt_movimiento="Slow push-in.",
        transicion="corte",
        sonido="Viento",
    )
    datos.update(cambios)
    return MomentoIA(**datos)


def _momentos() -> list[MomentoIA]:
    return [
        _momento(1, 1, 1),
        _momento(1, 2, 2),
        _momento(2, 1, 1, fuerte=True),
        _momento(2, 2, 2),
        _momento(2, 3, 3),
    ]


def _paquete(**cambios) -> PaqueteIA:
    datos = dict(narra="hombre", bloques=_bloques(), momentos=_momentos(), intro=INTRO)
    datos.update(outro_publico=OUTRO, outro_consejo=OUTRO)
    datos.update(cambios)
    return PaqueteIA(**datos)


def test_un_paquete_bueno_no_tiene_problemas():
    assert _builder().check(_paquete(), ACTS) == []


def test_bloques_que_no_cubren_un_acto():
    bloques = _bloques()[:2]  # falta el bloque de los párrafos 2-3 del acto 2
    problems = _builder().check(_paquete(bloques=bloques), ACTS)
    assert problems == [
        "Los bloques no cubren el acto 2 entero, en orden y sin repetir: faltan los párrafos 2, 3."
    ]


def test_momentos_que_se_pisan_o_se_pasan():
    momentos = _momentos() + [_momento(2, 3, 4)]
    problems = _builder().check(_paquete(momentos=momentos), ACTS)
    assert any("se repiten o se pisan los párrafos 3" in p for p in problems)
    assert any("el párrafo 4 no existe (el acto tiene 3)" in p for p in problems)


def test_un_acto_que_no_existe():
    bloques = _bloques() + [
        BloqueIA(acto=9, desde=1, hasta=1, indicacion="", enfasis=[], pausa="corta")
    ]
    problems = _builder().check(_paquete(bloques=bloques), ACTS)
    assert "Hay un bloque o un momento en el acto 9, que el relato no tiene." in problems


def test_un_enfasis_mal_copiado_se_saltea():
    bloques = _bloques()
    bloques[1] = bloques[1].model_copy(update={"enfasis": ["siluetas"]})  # está en otro bloque
    paquete = _paquete(bloques=bloques)
    assert _builder().check(paquete, ACTS) == []  # Spec-930: antes tiraba el paquete entero
    script = _builder().build(paquete, ACTS, uuid.uuid4(), CONTENT)
    assert script.bloques[1].marcas == []
    assert [m.texto for m in script.bloques[0].marcas] == ["Nunca"]


def test_acomodar_los_rangos_sin_la_ia():
    """Spec-930: huecos, pisadas, párrafos y actos que no existen."""
    bloques = _bloques()[:2] + [
        BloqueIA(acto=0, desde=1, hasta=1, indicacion="", enfasis=[], pausa="corta")
    ]
    momentos = [_momento(1, 2, 2), _momento(2, 1, 2), _momento(2, 1, 1), _momento(2, 2, 9)]
    roto = _paquete(bloques=bloques, momentos=momentos, intro="palabra " * 50)
    arreglado = _builder().repair(roto, ACTS)
    assert [(b.acto, b.desde, b.hasta) for b in arreglado.bloques] == [(1, 1, 2), (2, 1, 3)]
    assert [(m.acto, m.desde, m.hasta) for m in arreglado.momentos] == [
        (1, 1, 2), (2, 1, 1), (2, 2, 2), (2, 3, 3),
    ]  # fmt: skip
    assert _builder().build(arreglado, ACTS, uuid.uuid4(), CONTENT).bloques


def test_lo_que_no_se_puede_acomodar():
    sin_acto_2 = _paquete(bloques=_bloques()[:1])
    persona = _paquete(momentos=[*_momentos()[:4], _momento(2, 3, 3, prompt_imagen="A man")])
    assert _builder().repair(sin_acto_2, ACTS) is None
    assert _builder().repair(persona, ACTS) is None
    # En el último intento, lo que se puede sacar se saca.
    assert _builder().repair(sin_acto_2, ACTS, last=True).bloques[-1].hasta == 3
    prompt = "A dark forest, a man standing by the road, thin mist. No people."
    persona = _paquete(momentos=[*_momentos()[:4], _momento(2, 3, 3, prompt_imagen=prompt)])
    limpio = _builder().repair(persona, ACTS, last=True).momentos[-1]
    assert limpio.prompt_imagen == "A dark forest, thin mist. No people."
    solo = _paquete(momentos=[*_momentos()[:4], _momento(2, 3, 3, prompt_imagen="A man")])
    assert _builder().repair(solo, ACTS, last=True).momentos[-1].prompt_imagen == "ruta"
    # Sin imágenes en el acto 2, o con los párrafos numerados de corrido, también.
    prestado = _builder().repair(_paquete(momentos=_momentos()[:2]), ACTS, last=True).momentos
    assert [(m.acto, m.desde, m.hasta) for m in prestado] == [(1, 1, 1), (1, 2, 2), (2, 1, 3)]
    corrido = _paquete(momentos=[*_momentos()[:2], _momento(2, 6, 7), _momento(2, 4, 5)])
    assert _builder().repair(corrido, ACTS) is None
    repartido = _builder().repair(corrido, ACTS, last=True).momentos
    assert [(m.acto, m.desde, m.hasta) for m in repartido[2:]] == [(2, 1, 1), (2, 2, 3)]
    assert _builder().repair(_paquete(momentos=[]), ACTS, last=True) is None


def test_cualquier_respuesta_con_alguna_imagen_termina_en_un_paquete():
    """Spec-930: rangos al azar, actos que no existen, personas en los prompts."""
    rnd = random.Random(930)
    builder = _builder()
    acts = narrative_acts.split(CONTENT)
    acts.structure = "corto"  # si no, relee la config en cada vuelta
    for _ in range(500):

        def rango():
            return dict(acto=rnd.randint(0, 3), desde=rnd.randint(-1, 9), hasta=rnd.randint(-1, 9))

        momentos = [
            _momento(**rango(), prompt_imagen=rnd.choice(["A road", "A man", "Mist, a face"]))
            for _ in range(rnd.randint(1, 9))
        ]
        bloques = [
            BloqueIA(**rango(), indicacion="", enfasis=["nada"], pausa="corta")
            for _ in range(rnd.randint(0, 9))
        ]
        paquete = builder.repair(_paquete(momentos=momentos, bloques=bloques), acts, last=True)
        if paquete is None:  # ninguna imagen en un acto que exista
            assert not any(m.acto in (1, 2) for m in momentos)
            continue
        assert not [p for p in builder.check(paquete, acts) if "momentos: tienen" not in p]
        assert builder.build(paquete, acts, uuid.uuid4(), CONTENT).momentos


def test_pocos_momentos_para_un_relato_largo():
    largo = narrative_acts.split(
        "## Acto 1\n\n" + "\n\n".join(f"Párrafo {n}." for n in range(1, 21))
    )
    paquete = _paquete(
        bloques=[BloqueIA(acto=1, desde=1, hasta=20, indicacion="", enfasis=[], pausa="larga")],
        momentos=[_momento(1, 1, 20)],
    )
    assert "Hay 1 momentos: tienen que ser entre 10 y 15." in _builder().check(paquete, largo)


def test_prompt_con_una_persona_pero_no_las_negadas():
    momentos = _momentos()
    momentos[3] = momentos[3].model_copy(
        update={"prompt_imagen": "A dark forest with a man standing, no creatures, without faces"}
    )
    problems = _builder().check(_paquete(momentos=momentos), ACTS)
    assert problems == [
        "El momento 4 usa «man» en un prompt: en pantalla no hay personas ni la amenaza."
    ]


def test_el_outro_puede_cerrar_con_otra_despedida_y_se_chequean_los_largos():
    # Spec-830: «Buenas noches» ya no es obligatorio; cada relato puede despedirse distinto.
    problems = _builder().check(_paquete(intro="Hola.", outro_consejo=OUTRO + " Chau."), ACTS)
    assert not any("Buenas noches" in p for p in problems)
    assert "La intro tiene 1 palabras: tiene que tener entre 25 y 35." in problems
    # Spec-920: cada versión del outro se chequea aparte.
    problems = _builder().check(_paquete(outro_consejo=OUTRO * 3), ACTS)
    assert len(problems) == 1 and "outro_consejo" in problems[0]


def test_quedan_las_dos_versiones_del_outro_y_va_la_primera():
    otro = OUTRO.replace("Conozco", "Aconsejo")
    paquete = _paquete(outro_consejo=otro)
    script = _builder().build(paquete, ACTS, uuid.uuid4(), CONTENT)
    assert script.calabaza.outro == OUTRO
    assert script.calabaza.outros == {"publico": OUTRO, "consejo": otro}


def test_armar_el_paquete():
    narrative_id = uuid.uuid4()
    script = _builder().build(_paquete(), ACTS, narrative_id, CONTENT)

    assert script.lector == "Lucas"
    assert script.parrafos_por_acto == {1: 2, 2: 3}
    assert script.bloques[0].marcas[0].model_dump() == {
        "desde_palabra": 0,
        "hasta_palabra": 0,
        "texto": "Nunca",
    }
    # «siluetas» es la palabra 1 del bloque (párrafos 2-3 del acto 2).
    assert script.bloques[2].marcas[0].desde_palabra == 1
    assert script.momentos[0].transicion == "Corte"  # de la lista, aunque vino en minúscula
    assert script.momentos[2].tipo == "video"  # el momento fuerte
    assert len(script.narrative_hash) == 16
    assert _builder().build(_paquete(), ACTS, narrative_id, CONTENT).seed == script.seed


def test_find_phrase_ignora_mayusculas_y_signos_y_no_pisa():
    tokens = "¿Quién anda ahí? Nadie. ¿Quién anda?".split()
    assert find_phrase(tokens, "quién anda", set()) == (0, 1)
    assert find_phrase(tokens, "quién anda", {0, 1}) == (4, 5)
    assert find_phrase(tokens, "nadie", set()) == (3, 3)
    assert find_phrase(tokens, "alguien", set()) is None
