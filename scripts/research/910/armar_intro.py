"""Spec-910: el intro completo con las tomas copiadas del storyboard, armado como en el sitio.

Trabaja sobre una copia (tmp/910/intro_completo): no toca data/. La voz va sin adelanto: el
storyboard ya adelanta la boca un cuadro (hoy el armado le suma 0,12 s porque LTX se atrasa).
"""
import shutil
from pathlib import Path

from src.application.services.calabaza import config as c
from src.application.services.calabaza.estado import Estado, Toma, TomasDeTramo
from src.application.services.calabaza.montaje import armar

RAIZ = Path(__file__).resolve().parents[3]
INTRO = next((RAIZ / "data/dev/calabaza").glob("*/intro"))
sal = RAIZ / "tmp/910/intro_completo"
sal.mkdir(parents=True, exist_ok=True)
e = Estado.leer(INTRO)
shutil.copy(INTRO / e.voz, sal / e.voz)
(sal / "tomas").mkdir(exist_ok=True)
for t in e.tramos:
    marca = "_brazo2" if t.n == 2 else ""
    semilla = 11 if t.n == 2 else 23  # con la 11 la boca a veces brillaba de violeta
    a = f"tomas/{t.n}.mp4"
    shutil.copy(RAIZ / f"tmp/910/p2/intro_{t.n}_prof_f1_s{semilla}{marca}_cruda.mp4", sal / a)
    e.tomas[t.clave] = TomasDeTramo(tomas=[Toma(semilla=11, archivo=a, ver=a, escala=1, sirve=True)], elegida=11)
cfg, bib = c.config().model_copy(deep=True), c.biblioteca()
cfg.armado.voz_antes_s = 0.0
print(armar(e, sal, cfg, bib, "intro", "El monte prohibido", "storyboard"))
