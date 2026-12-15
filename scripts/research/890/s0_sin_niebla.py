"""Spec-890 S0: «Los excursionistas» sin niebla (a) y además con el punto de vista (b).

Corre el arnés de la app (IA local + ComfyUI) sobre una copia en tmp/890/s0<v>/, con una copia de
config/miniatura/ cambiada (tmp/890/config_<v>/). Prod solo se lee. La semilla de la tanda es la de
la tanda 2 de prod, para comparar.

Uso (en el host): set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 \
    PYTHONPATH=. uv run python scripts/research/890/s0_sin_niebla.py a|b
"""

import asyncio
import json
import random
import shutil
import sqlite3
import sys
from pathlib import Path

from src.application.services.miniatura import arnes as arnes_mod
from src.application.services.miniatura import arte as arte_mod
from src.application.services.miniatura import imagen as im_
from src.application.services.miniatura import textos as textos_
from src.domain.thumbnail import Batch, Thumbnail
from src.infrastructure.adapters.comfy.client import ComfyClient
from src.infrastructure.factories import LLMFactory
from src.presentation.thumbnail_jobs import liberar_llm

SID = "c28b2c74-27d9-4e94-8544-a98e764fb50d"
PROD = Path("data/prod/miniaturas") / SID
SEMILLA = 626279  # la de la tanda 2 de prod
V = sys.argv[1]
TMP = Path("tmp/890")
CARPETA = TMP / f"s0{V}"
CONFIG = TMP / f"config_{V}"

# ── A: sin niebla, nítida ──────────────────────────────────────────────────────
A = {
    "noche.md": [
        (
            "A real, underexposed photograph taken in the dead of night, very low light, thick dark grey fog. The sky is black, the background sinks into deep shadow and fog, the shapes far away are barely visible.",
            "A real, sharp, highly detailed photograph taken in the dead of night, very low light, crisp focus, clear night air. The sky is black, the background sinks into deep shadow, the shapes far away are barely visible.",
        )
    ],
    "noche_exterior.md": [("in the night fog.", "in the dark night.")],
    "escenario.md": [
        (
            "Cold damp night air, low fog close to the ground. Heavy film grain, dirty scratched texture.",
            "Cold clear night air, sharp focus, crisp real detail.",
        )
    ],
    "fotografiar_escenario.md": [
        (
            "Faint diffuse moonglow through the fog, most of the image in deep darkness, shapes barely visible. Real textures of what is there. Natural film grain.",
            "A faint cold glow from the night sky, most of the image in deep darkness, shapes barely visible. Real textures of what is there, sharp focus, crisp detail.",
        )
    ],
    "una_foto.md": [
        ("of a creature at night in deep fog, with", "of a creature at night, with"),
        (
            "by a thin, faint, translucent rim of slightly paler fog hugging its outline",
            "by a thin, faint rim of cold light hugging its outline",
        ),
        ("fades into dark grey fog in layers", "fades into darkness in layers"),
    ],
    "ia_foto_sistema.md": [
        ("la niebla gris, el color frío", "el color frío"),
        (
            "**Siempre es de noche y hay niebla**, aunque la ilustradora diga otra cosa: muy poca luz, cielo negro, el fondo casi negro que se pierde en una niebla gris oscura. Nunca nombres el día, el amanecer, el atardecer, el sol, un cielo claro ni una niebla blanca o brillante.",
            "**Siempre es de noche, sin niebla y con todo nítido**, aunque la ilustradora diga otra cosa: muy poca luz, cielo negro, el fondo casi negro, con detalle. Nunca nombres el día, el amanecer, el atardecer, el sol ni un cielo claro, y nunca la niebla, la bruma ni el humo (le quitan detalle a la foto).",
        ),
        (
            "un borde fino de niebla apenas más clara, ceñido al contorno",
            "un borde fino de luz fría, ceñido al contorno",
        ),
        (
            "adelante oscuro, la niebla gris por capas, con lo lejano apenas visible (en un exterior; en un interior, la niebla solo afuera, por la ventana, y el borde de niebla ceñido a la figura);",
            "adelante oscuro y lo lejano apenas visible en la oscuridad, todo nítido;",
        ),
    ],
    "ia_foto_tomas_en_su_lugar.md": [
        ("los árboles, el monte y la niebla, solo afuera", "los árboles y el monte, solo afuera")
    ],
    "ia_sistema.md": [
        (
            "y la atmósfera (niebla en capas que se mueve entre los troncos, un brillo tenue y frío en el horizonte, la humedad)",
            "y la atmósfera (un brillo tenue y frío en el horizonte, la humedad)",
        ),
        ("deep in the fog, only more trees", "deep in the dark, only more trees"),
        ("si se pierde en la niebla o en la oscuridad", "si se pierde en la oscuridad"),
    ],
}

# ── B: desde dónde se mira ─────────────────────────────────────────────────────
B = {
    "ia_sistema.md": [
        (
            "Devolvé:\n",
            "Devolvé:\n- punto_de_vista: en inglés, una frase: **desde dónde se mira**, mirando el boceto del lugar y lo que ella escribió. Si está dibujado desde adentro de algo (una carpa, un auto, una cueva, un cuarto) o detrás de algo, decilo, con lo que enmarca la vista y lo que se ve del otro lado (por ejemplo, «Seen from inside a dark tent, looking out through its open entrance: the inner tent walls frame the view on both sides, and the night forest is outside»). Si se mira desde afuera, también («Seen from outside, …»).\n",
        )
    ],
    "ia_ubicar.md": [
        (
            "No agregues nada que no esté dibujado.",
            "Si el boceto está dibujado desde adentro de algo (una carpa, un auto, una cueva), lo que enmarca la vista es su pared o su techo **por dentro**: nombralo así («inner wall of the tent», «open tent entrance»), nunca como un objeto que se ve desde afuera. No agregues nada que no esté dibujado.",
        )
    ],
    "ia_foto_tomas_en_su_lugar.md": [
        (
            "- reimaginar_angulo: otro ángulo y otro punto del mismo tipo de lugar",
            "- reimaginar_angulo: otro ángulo y otro punto del mismo tipo de lugar, **desde el mismo lado** (si se mira desde adentro, sigue siendo desde adentro)",
        ),
        (
            "Hay dos tomas de la misma composición:",
            "**Cada prompt empieza por desde dónde se mira, tal como lo dice el lugar** (por ejemplo, «Seen from inside the tent, looking out through its open entrance»): la cámara está ahí.\n\nHay dos tomas de la misma composición:",
        ),
    ],
}


def preparar_config() -> None:
    if CONFIG.exists():
        shutil.rmtree(CONFIG)
    shutil.copytree("config/miniatura", CONFIG)
    cambios = {k: list(v) for k, v in A.items()}
    if V == "b":
        for k, v in B.items():
            cambios.setdefault(k, []).extend(v)
    for archivo, pares in cambios.items():
        p = CONFIG / "prompts" / archivo
        s = p.read_text(encoding="utf-8")
        for viejo, nuevo in pares:
            assert viejo in s, (archivo, viejo[:60])
            s = s.replace(viejo, nuevo)
        p.write_text(s, encoding="utf-8")
    arte_yaml = CONFIG / "arte.yaml"
    s = arte_yaml.read_text(encoding="utf-8")
    s = s.replace(
        "  bright fog: []\n  white fog: []\n",
        "  fog: [niebla, fog]\n  mist: [niebla, bruma, mist]\n  haze: [bruma, haze]\n",
    )
    s = s.replace(
        "niebla: { gris: 110, fuerza: 0.85, oscuro: 0.30 }",
        "niebla: { gris: 110, fuerza: 0.0, oscuro: 0.45 }",
    )
    arte_yaml.write_text(s, encoding="utf-8")
    arte_mod.CONFIG = CONFIG
    arte_mod.arte.cache_clear()
    arte_mod._plantilla_prompt.cache_clear()


def preparar_carpeta() -> Thumbnail:
    if CARPETA.exists():
        shutil.rmtree(CARPETA)
    (CARPETA / "piezas").mkdir(parents=True)
    shutil.copytree(PROD / "bocetos", CARPETA / "bocetos")
    for f in (
        "personaje.png",
        "personaje_crudo.png",
        "personaje_mascara.png",
        "personaje_qwen.png",
    ):
        shutil.copy(PROD / "piezas" / f, CARPETA / "piezas" / f)  # el personaje no cambia
    db = sqlite3.connect("file:data/prod/stories.db?mode=ro", uri=True)
    d = json.loads(db.execute("select data from thumbnail where story_id=?", (SID,)).fetchone()[0])
    (TMP / "prod_thumbnail.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
    t = Thumbnail(**d)
    t.batches = []
    t.parts = {k: v for k, v in t.parts.items() if k == "personaje"}
    return t


def con_punto_de_vista() -> None:
    """B1/B2 para el spike: un campo más en la salida y el código lo pone primero."""

    class Salida(textos_._Salida):
        punto_de_vista: str = ""

    textos_._Salida = Salida
    separar_ = textos_.separar

    async def separar(llm, i, input_hash, bocetos=None, medido="", ventana=None):
        captura = {}
        gs = textos_.generate_structured

        async def gs_(*a, **k):
            r = await gs(*a, **k)
            captura["r"] = r[0]
            return r

        textos_.generate_structured = gs_
        try:
            t = await separar_(llm, i, input_hash, bocetos, medido, ventana)
        finally:
            textos_.generate_structured = gs
        pdv = " ".join(getattr(captura["r"], "punto_de_vista", "").split())
        print("punto de vista:", pdv)
        PDV["v"] = pdv
        if pdv:
            t.escenario = f"{pdv} {t.escenario}"
        return t

    textos_.separar = separar
    de_noche_ = textos_.de_noche

    def de_noche(prompt_, interior, halloween):
        out = de_noche_(prompt_, interior, halloween)
        pdv = PDV.get("v", "")
        return f"{pdv} {out}" if pdv and not prompt_.startswith(pdv) else out

    textos_.de_noche = de_noche


PDV: dict[str, str] = {}


async def main() -> None:
    preparar_config()
    t = preparar_carpeta()
    im_.poner_niebla = lambda im, *_a, **_k: im.convert("RGB")  # A4
    random.randint = lambda _a, _b: SEMILLA
    arnes = arnes_mod.Arnes(
        ComfyClient(timeout=3600), CARPETA, llm=LLMFactory.get_provider(), liberar_llm=liberar_llm()
    )
    if V == "a":  # los textos de prod, fijos (solo cambian los prompts de la foto)
        fijos = t.texts

        async def textos(_thumb):
            return fijos

        arnes.textos = textos
    else:
        t.texts = None
        con_punto_de_vista()
    async for paso in arnes.armar(t):
        if isinstance(paso, Batch):
            t.batches.append(paso)
            print("tanda", paso.seconds, "s", paso.luz)
        else:
            print(paso)
    (CARPETA / "thumbnail.json").write_text(t.model_dump_json(indent=1))
    print(json.dumps(t.texts.model_dump(), ensure_ascii=False, indent=1))


asyncio.run(main())
