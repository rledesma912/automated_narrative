"""El arte común de las miniaturas: `config/miniatura/arte.yaml` (Spec-790 D6, D17, Spec-890).

Lo valida un modelo al cargar: 4 plantillas (D21) y 4 composiciones, tonos con 3 colores, el tono
por defecto que exista, las luces (D4) y lo que tapa (P1). Los prompts de cada paso viven en
`config/miniatura/prompts/<paso>.md` (D17).
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from src.messages import message

CONFIG = Path("config/miniatura")

Rgb = Annotated[list[int], Field(min_length=3, max_length=3)]


class Lienzo(BaseModel):
    ancho: int = 1280
    alto: int = 720
    calidad_jpg: int = 90


class Plantilla(BaseModel):
    """Sin la casilla: dónde y de qué tamaño va la figura (D21)."""

    nombre: str
    cx: float = Field(ge=0, le=1)
    alto: float = Field(gt=0, le=1.5)
    recorte: float = Field(gt=0, le=1)


class Composicion(BaseModel):
    """Con la casilla «Lo dibujé en el lugar donde va»: su composición, con otra semilla."""

    nombre: str


class PersonajeArte(BaseModel):
    cambio_foto: float = Field(default=0.50, ge=0, le=1)  # E11: Z-Image sobre el personaje


class ColorArte(BaseModel):
    tope_desaturado: float = 40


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


class ConNiebla(BaseModel):
    """Spec-890 §13.2: la quinta opción, la primera con un poco de niebla."""

    clave: str
    nombre: str
    pedido: str  # en inglés, se suma al de la luz


class Tapa(BaseModel):
    """Spec-890 P1: lo que tapa a la figura (la IA nombra, SAM 3 recorta, la IA elige)."""

    cosas: int = Field(default=10, ge=1, le=20)
    umbral: float = Field(default=0.4, gt=0, lt=1)
    votos: int = Field(default=3, ge=1)


class Arte(BaseModel):
    lienzo: Lienzo = Field(default_factory=Lienzo)
    plantillas: dict[str, Plantilla]
    composiciones: dict[str, Composicion]
    # Spec-890: los nombres de las opciones de las tandas de antes (se siguen viendo)
    nombres_viejos: dict[str, str] = Field(default_factory=dict)
    personaje: PersonajeArte = Field(default_factory=PersonajeArte)
    color: ColorArte = Field(default_factory=ColorArte)
    titulo: Titulo  # Spec-850
    luces: dict[str, OpcionLuz]  # Spec-890 D4: la primera es la de siempre
    con_niebla: ConNiebla
    tapa: Tapa = Field(default_factory=Tapa)  # Spec-890 P1
    tonos: dict[str, Tono]
    tono_por_defecto: str

    @field_validator("plantillas", "composiciones")
    @classmethod
    def _cuatro(cls, v: dict) -> dict:
        if len(v) != 4:
            raise ValueError(message("miniatura.arte_cuatro_plantillas"))
        return v

    @model_validator(mode="after")
    def _tono(self) -> "Arte":
        if self.tono_por_defecto not in self.tonos:
            raise ValueError(message("miniatura.arte_tono_inexistente", tono=self.tono_por_defecto))
        for clave in [*self.composiciones, *self.nombres_viejos, self.con_niebla.clave]:
            if clave in self.plantillas:
                raise ValueError(message("miniatura.arte_clave_repetida", clave=clave))
        if not self.luces:
            raise ValueError(message("miniatura.arte_sin_luces"))
        return self

    @property
    def luz_por_defecto(self) -> str:
        """Spec-890 D4: la primera de `luces` (la de las miniaturas que no tienen el dato)."""
        return next(iter(self.luces))

    def luz_valida(self, luz: str) -> str:
        return luz if luz in self.luces else self.luz_por_defecto

    def opciones(self, en_su_lugar: bool) -> dict[str, str]:
        """Las 4 composiciones que se arman (clave → nombre en pantalla), sin la de la niebla."""
        fuente = self.composiciones if en_su_lugar else self.plantillas
        return {k: v.nombre for k, v in fuente.items()}

    def nombres(self) -> dict[str, str]:
        """Todas las opciones posibles, también las de antes (la vista y las rutas)."""
        return {
            **self.opciones(False),
            **self.opciones(True),
            self.con_niebla.clave: self.con_niebla.nombre,
            **self.nombres_viejos,
        }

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
