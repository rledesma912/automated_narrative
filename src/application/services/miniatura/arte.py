"""El arte común de las miniaturas: `config/miniatura/arte.yaml` (Spec-790 D6, D17, Spec-890).

Lo valida un modelo al cargar: 4 plantillas (D21) y 4 composiciones, tonos con 3 colores, el tono
por defecto que exista, las luces (D4) y lo que tapa (P1). Los prompts de cada paso viven en
`config/miniatura/prompts/<paso>.md` (D17).
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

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
    fondo: str  # Spec-960: dónde queda la única zona clara, en las libres


class Libre(BaseModel):
    """Spec-960 D10: sus bocetos juntos, con otro encuadre."""

    nombre: str
    como: Literal["cerca", "espejo"]
    parte: float = Field(default=0.74, gt=0.3, le=1)
    encuadre: str = ""  # en inglés


class Cabezas(BaseModel):
    """Spec-960 D12: que no aparezca una segunda criatura."""

    texto: str = "head:4"
    umbral: float = Field(default=0.4, gt=0, lt=1)
    minimo: float = Field(default=0.25, gt=0, lt=1)
    intentos: int = Field(default=3, ge=1)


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
    noche: NocheArte = Field(default_factory=NocheArte)
    titulo: Titulo  # Spec-850
    luces: dict[str, OpcionLuz]  # Spec-890 D4: la primera es la de siempre
    de_su_dibujo: int = Field(default=2, ge=1, le=4)  # Spec-960 D10
    libres: dict[str, Libre]
    tomas: dict[str, Composicion]
    cabezas: Cabezas = Field(default_factory=Cabezas)
    mas_clara: float = Field(default=0.35, ge=0, le=1)  # Spec-960 D11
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
        for clave in [
            *self.composiciones,
            *self.nombres_viejos,
            *self.libres,
            *self.tomas,
        ]:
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
        """Las que salen de su dibujo (clave → nombre en pantalla): se arman las primeras
        `de_su_dibujo`."""
        fuente = self.composiciones if en_su_lugar else self.plantillas
        return {k: v.nombre for k, v in fuente.items()}

    def nombres(self) -> dict[str, str]:
        """Todas las opciones posibles, también las de antes (la vista y las rutas)."""
        return {
            **self.opciones(False),
            **self.opciones(True),
            **{k: v.nombre for k, v in {**self.libres, **self.tomas}.items()},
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
