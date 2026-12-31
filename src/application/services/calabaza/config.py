"""La config del video de la Calabaza (`config/calabaza/`) y su biblioteca (`data/banco/calabaza/`)."""

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel

from src.config import settings
from src.messages import message

CONFIG = Path("config/calabaza")
WORKFLOWS = CONFIG / "workflows"
CUALES = ("intro", "outro")


class Voz(BaseModel):
    motor: str
    voz: str
    pausa_s: float
    cola_s: dict[str, float]
    espera_s: float
    vram_necesaria_mb: float


class Plan(BaseModel):
    tramo_max_s: float
    silencio_min_s: float
    tope_medio: int
    medio_cada: int


class Tomas(BaseModel):
    receta: str
    escala_audio: float
    ancho_1: int
    alto_1: int
    fps: int
    semillas: list[int]
    por_tramo: int
    intentos: int
    zoom_max: float
    vram_necesaria_mb: float
    espera_gpu_s: float
    guia_filtro: str
    guia_hz: int


class Armado(BaseModel):
    ancho: int
    alto: int
    fps: int
    voz_antes_s: float
    fuente: str
    arriba: str
    por_letra_s: float
    leer_titulo_s: float
    glitch_cuadros: int
    oscurecer_cripta: float


class ConBanco(BaseModel):
    """Lo que cambia cuando las tomas copian al muñeco (Spec-910 P4)."""

    tomas: dict
    armado: dict
    violeta_max: float


class Estimado(BaseModel):
    voz_base_s: float
    voz_por_palabra_s: float
    toma_base_s: float
    toma_por_segundo_s: float
    carga_modelo_s: float
    armar_s: float
    guia_por_segundo_s: float
    movimientos_s: float


class Config(BaseModel):
    voz: Voz
    plan: Plan
    tomas: Tomas
    armado: Armado
    banco: ConBanco
    estimado: Estimado

    def para(self, metodo: str) -> "Config":
        """La config del método con que se hace este intro u outro (`Estado.metodo`)."""
        if metodo != "banco":
            return self
        return self.model_copy(
            update={
                "tomas": self.tomas.model_copy(update=self.banco.tomas),
                "armado": self.armado.model_copy(update=self.banco.armado),
            }
        )


@lru_cache
def config() -> Config:
    return Config(**yaml.safe_load((CONFIG / "calabaza.yaml").read_text(encoding="utf-8")))


def texto(nombre: str, **datos: object) -> str:
    """Un texto de `config/calabaza/prompts/`, con sus datos."""
    crudo = (CONFIG / "prompts" / f"{nombre}.md").read_text(encoding="utf-8").strip()
    return crudo.format(**datos) if datos else crudo


def prompt(plano: str) -> str:
    """Lo que lee LTX para una toma hablada en ese plano (en positivo, D8)."""
    return texto("habla", plano=texto(f"plano_{plano}"))


def prompt_banco(plano: str, gesto: str) -> str:
    """Lo mismo para una toma que copia al muñeco (Spec-910): además, qué hace con el brazo."""
    return texto("habla_banco", plano=texto(f"plano_{plano}_banco"), gesto=gesto)


# ── la biblioteca ────────────────────────────────────────────────────────────


class Pose(BaseModel):
    pose: str
    archivo: str
    cabeza: tuple[float, float, float, float]  # la caja de la cabeza, en fracciones del cuadro


class Biblioteca(BaseModel):
    carpeta: Path
    cripta: Path
    ojos_se_apagan: Path
    poses: dict[str, list[Pose]]  # plano → poses

    def pose(self, plano: str, nombre: str) -> Pose:
        return next(p for p in self.poses[plano] if p.pose == nombre)

    def archivo(self, pose: Pose) -> Path:
        return self.carpeta / pose.archivo


def biblioteca() -> Biblioteca:
    """Lee `banco.yaml` y chequea que esté todo; si no, un error para Lucas."""
    carpeta = Path(settings.banco_dir) / "calabaza"
    ficha = carpeta / "banco.yaml"
    if not ficha.exists():
        raise ValueError(message("calabaza.falta_biblioteca", detalle=str(ficha)))
    d = yaml.safe_load(ficha.read_text(encoding="utf-8"))
    b = Biblioteca(
        carpeta=carpeta,
        cripta=carpeta / d["cripta"]["archivo"],
        ojos_se_apagan=carpeta / d["ojos_se_apagan"]["archivo"],
        poses={plano: [Pose(**p) for p in lista] for plano, lista in d["poses"].items()},
    )
    faltan = [
        str(p)
        for p in [b.cripta, b.ojos_se_apagan, *(b.archivo(x) for v in b.poses.values() for x in v)]
        if not p.exists()
    ]
    if faltan or not b.poses.get("medio") or not b.poses.get("cerca"):
        raise ValueError(message("calabaza.falta_biblioteca", detalle=", ".join(faltan) or "poses"))
    return b


def carpeta_de(narrative_id: str, cual: str) -> Path:
    if settings.calabaza_dir:
        base = Path(settings.calabaza_dir)
    else:
        base = Path(settings.database_url.split("///", 1)[-1]).parent / "calabaza"
    return base / str(narrative_id) / cual
