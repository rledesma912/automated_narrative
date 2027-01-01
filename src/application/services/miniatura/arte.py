"""El arte común de las miniaturas: `config/miniatura/arte.yaml` (Spec-790 D6, D17, Spec-890).

Lo valida un modelo al cargar: las opciones de cada encuadre, las poses del banco (Spec-970), tonos
con 3 colores, el tono por defecto que exista y las luces (D4). Los prompts de cada paso viven en
`config/miniatura/prompts/<paso>.md` (D17).
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from src.messages import message

CONFIG = Path("config/miniatura")

Rgb = Annotated[list[int], Field(min_length=3, max_length=3)]


class Lienzo(BaseModel):
    ancho: int = 1280
    alto: int = 720
    calidad_jpg: int = 90


class Composicion(BaseModel):
    """Una opción: su nombre en pantalla."""

    nombre: str


class MockupArte(BaseModel):
    """Spec-970 D4: los números del mockup."""

    # sin la casilla: dónde va el centro de la figura (del ancho) y cuánto mide (del alto)
    lados: dict[Literal["izq", "centro", "der"], float]
    altos: dict[Literal["cerca", "media", "lejos"], float]
    parte: float = Field(default=0.8, gt=0.3, le=1)  # el segundo encuadre
    # cuándo sirve una ubicación detrás de lo que la tapa (qué parte se ve)
    cabeza_a_la_vista: float = Field(default=0.85, gt=0, le=1)
    mano_a_la_vista: float = Field(default=0.4, gt=0, lt=1)
    cuerpo_a_la_vista: float = Field(default=0.45, gt=0, le=1)
    umbral: float = Field(default=0.3, gt=0, lt=1)  # de SAM 3, sobre los dibujos


class Pose(BaseModel):
    """Una pose del banco: un muñeco ya dibujado (PNG con alfa) y dónde necesita lo que lo tapa
    (fracciones del cuadro)."""

    archivo: str
    escala: float
    x: float
    y: float
    borde: float  # el borde derecho de lo que tapa
    grueso: float
    altura: float = Field(ge=0, le=1)  # qué altura del boceto se encuadra (1 = abajo)
    tinte: Rgb
    manos: int

    @property
    def ruta(self) -> Path:
        return CONFIG / "poses" / self.archivo


class PersonajeArte(BaseModel):
    cambio_foto: float = Field(default=0.50, ge=0, le=1)  # E11: Z-Image sobre el personaje


class ColorArte(BaseModel):
    tope_desaturado: float = 40
    # Spec-960 D4: cuánto pesa el tono y el contraste del final
    tono: float = Field(default=0.7, ge=0, le=1)
    sombras: float = Field(default=0.02, ge=0, lt=0.5)
    luces: float = Field(default=0.995, gt=0.5, le=1)
    techo: int = Field(default=235, ge=128, le=255)
    rango_minimo: int = 60


class NocheArte(BaseModel):
    """Spec-960 D13: la luz en la figura y el resto, casi negro, como en el canal."""

    desde: float = Field(default=0.4, ge=0, le=1)
    iluminado: float = Field(default=0.16, gt=0, le=1)
    brillo: int = Field(default=60, ge=1, le=254)
    lejos: float = Field(default=0.15, ge=0, le=1)
    borde: float = Field(default=0.1, ge=0, le=1)


class Tono(BaseModel):
    nombre: str
    colores: Annotated[list[Rgb], Field(min_length=3, max_length=3)]
    fuerza: float = Field(ge=0, le=1)
    figura: bool = False  # Halloween: el naranja sale de las luces de la figura
    lugares: list[str] = Field(default_factory=list)


class DisenoTitulo(BaseModel):
    """Spec-850 §2.3: un diseño del texto (fracciones del cuadro; los px, del cuerpo de letra)."""

    nombre: str
    ancho: Annotated[list[float], Field(min_length=2, max_length=2)]
    alto: float
    renglones: Annotated[list[int], Field(min_length=2, max_length=2)]
    enlaces: float = 1.0  # el tamaño de las palabras de enlace
    minimo: int
    maximo: int
    llenar: bool = False  # se prefiere un bloque que llene el ancho


class Titulo(BaseModel):
    """Spec-850: el texto en la miniatura."""

    disenos: dict[str, DisenoTitulo]
    colores: dict[str, Rgb]
    nombres_colores: dict[str, str]
    por_defecto: str
    con_halloween: str
    oscuro: Rgb
    contorno: float = 0.075
    margen: int = 40
    duracion: Annotated[list[int], Field(min_length=2, max_length=2)]
    tapa_cara: float = 0.005
    tapa_figura: float = 0.10
    # Spec-950: cuando con lo de arriba no hay lugar
    se_ve: float = Field(default=0.15, gt=0, lt=1)
    tapa_lo_que_se_ve: float = 0.10
    renglones_a_mano: int = 5
    letra_a_mano: Annotated[list[int], Field(min_length=2, max_length=2)] = [24, 260]
    distancia: float = 0.16
    lugares: int = 6
    enlaces: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _colores(self) -> "Titulo":
        for c in (self.por_defecto, self.con_halloween, *self.nombres_colores):
            if c not in self.colores:
                raise ValueError(message("miniatura.arte_color_inexistente", color=c))
        return self


class OpcionLuz(BaseModel):
    """Spec-890 D4: una respuesta a «¿De dónde viene la luz?»."""

    nombre: str
    ayuda: str
    pedido: str  # en inglés, tal cual al pedido de la foto


class Control(BaseModel):
    """Spec-970 D6: que en la foto haya tantas cabezas y manos como en el mockup."""

    cabezas: str = "head:4"
    umbral_cabezas: float = Field(default=0.4, gt=0, lt=1)
    minimo_cabezas: float = Field(default=0.25, gt=0, lt=1)
    manos: str = "hand:6"
    umbral_manos: float = Field(default=0.5, gt=0, lt=1)
    minimo_manos: float = Field(default=0.12, gt=0, lt=1)
    intentos: int = Field(default=3, ge=1)


class Arte(BaseModel):
    lienzo: Lienzo = Field(default_factory=Lienzo)
    # Spec-970 D8: las opciones, por encuadre (el primero, como lo cuenta; el segundo, más cerca)
    encuadres: dict[Literal["1", "2"], list[str]]
    opciones: dict[str, Composicion]
    mockup: MockupArte
    poses: dict[str, Pose]
    # los nombres de las opciones de las tandas de antes (se siguen viendo)
    nombres_viejos: dict[str, str] = Field(default_factory=dict)
    personaje: PersonajeArte = Field(default_factory=PersonajeArte)
    color: ColorArte = Field(default_factory=ColorArte)
    noche: NocheArte = Field(default_factory=NocheArte)
    titulo: Titulo  # Spec-850
    luces: dict[str, OpcionLuz]  # Spec-890 D4: la primera es la de siempre
    luz_de_tela: str  # Spec-970 D10: con una sombra en una tela
    control: Control = Field(default_factory=Control)
    mas_clara: float = Field(default=0.35, ge=0, le=1)  # Spec-960 D11
    tonos: dict[str, Tono]
    tono_por_defecto: str

    @model_validator(mode="after")
    def _tono(self) -> "Arte":
        if self.tono_por_defecto not in self.tonos:
            raise ValueError(message("miniatura.arte_tono_inexistente", tono=self.tono_por_defecto))
        claves = [k for v in self.encuadres.values() for k in v]
        if set(claves) != set(self.opciones) or len(claves) != len(set(claves)):
            raise ValueError(message("miniatura.arte_encuadres"))
        for pose in self.poses.values():
            if not pose.ruta.exists():
                raise ValueError(message("miniatura.arte_pose", archivo=pose.archivo))
        if not self.luces:
            raise ValueError(message("miniatura.arte_sin_luces"))
        return self

    @property
    def luz_por_defecto(self) -> str:
        """Spec-890 D4: la primera de `luces` (la de las miniaturas que no tienen el dato)."""
        return next(iter(self.luces))

    def luz_valida(self, luz: str) -> str:
        return luz if luz in self.luces else self.luz_por_defecto

    def a_armar(self, encuadre: str) -> list[tuple[str, int]]:
        """Las cuatro fotos (opción, encuadre): dos de cada uno o, si eligió uno, las cuatro de
        ese."""
        if encuadre in self.encuadres:
            return [(k, int(encuadre)) for k in self.encuadres[encuadre]]
        return [(k, int(n)) for n, v in self.encuadres.items() for k in v[: len(v) // 2]]

    def nombres(self) -> dict[str, str]:
        """Todas las opciones posibles, también las de antes (la vista y las rutas)."""
        return {**{k: v.nombre for k, v in self.opciones.items()}, **self.nombres_viejos}

    def tono_del_lugar(self, descripcion: str) -> str:
        """D25: el tono que propone el lugar (la primera palabra del catálogo que aparece)."""
        texto = f" {descripcion.lower()} "
        # las excepciones (Halloween: la figura teñida) ganan a los tonos del lugar
        orden = sorted(self.tonos.items(), key=lambda kv: not kv[1].figura)
        for clave, tono in orden:
            if any(lugar.lower() in texto for lugar in tono.lugares):
                return clave
        return self.tono_por_defecto

    def tono_valido(self, tono: str, descripcion: str) -> str:
        return tono if tono in self.tonos else self.tono_del_lugar(descripcion)


@lru_cache(maxsize=1)
def arte() -> Arte:
    return Arte.model_validate(yaml.safe_load((CONFIG / "arte.yaml").read_text(encoding="utf-8")))


@lru_cache(maxsize=8)
def _plantilla_prompt(paso: str) -> str:
    return (CONFIG / "prompts" / f"{paso}.md").read_text(encoding="utf-8").strip()


def texto(paso: str, **datos: str) -> str:
    """Una plantilla de `prompts/` con sus huecos `{clave}` llenos (T3.3)."""
    out = _plantilla_prompt(paso)
    for clave, valor in datos.items():
        out = out.replace("{" + clave + "}", valor.strip())
    return out


def prompt(paso: str, descripcion: str = "") -> str:
    """El prompt de un paso con la descripción de la historia (D17)."""
    return _plantilla_prompt(paso).replace("{descripcion}", descripcion.strip())
