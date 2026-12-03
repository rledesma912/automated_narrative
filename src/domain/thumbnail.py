"""La miniatura de una historia (Spec-790 §2.8, versión de hoy §10.7).

Una por historia: lo que cargó Yael, las piezas armadas (el personaje y el escenario, que se
reusan mientras no cambien el boceto ni la descripción) y las tandas de 4 opciones.
Los archivos viven en `miniaturas/<story_id>/`; acá solo los nombres.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from src.utils.timezone import now_argentina

Figura = Literal["entidad", "protagonista"]
Color = Literal["desaturado", "byn"]
TipoBoceto = Literal["personaje", "escenario"]


class ThumbnailInput(BaseModel):
    """Lo que carga Yael en el formulario."""

    figure: Figura = "entidad"
    figure_description: str = ""
    place_description: str = ""
    color: Color = "desaturado"  # D23
    tone: str = ""  # D25: vacío = el que propone el lugar
    character_sketch: str | None = None  # nombre del archivo en la carpeta de la historia
    scene_sketch: str | None = None
    # Spec-840: «¿Qué está haciendo?» (llega a los textos y a los prompts de la foto, D5) y la
    # casilla «Lo dibujé en el lugar donde va»: las 4 opciones respetan sus dos bocetos juntos
    figure_action: str = ""
    en_su_lugar: bool = False
    # Spec-850: el texto, las palabras en color (su posición; None = la que propone el sistema) y
    # el color ("" = el que propone el sistema)
    title_text: str = ""
    title_accent: list[int] | None = None
    title_color: str = ""


class Part(BaseModel):
    """Una pieza armada (interna): el personaje con alfa o el escenario."""

    file: str
    input_hash: str
    seconds: float = 0.0


class ImageTexts(BaseModel):
    """T3.3 (D28): lo que la IA separa de las dos descripciones de Yael, en inglés y en positivo."""

    personaje: str
    escenario: str
    relacion: str = ""
    a_medio_ver: Literal["no", "poco", "mucho"] = "no"
    # Spec-840: lo que hace, en inglés y en positivo (lo que se ve y lo que queda tapado)
    accion: str = ""
    medido: str = ""  # Spec-840 D18: dónde dibujó cada cosa del lugar
    # Spec-860: dónde entra la niebla (interior: por la ventana, caja de 0 a 1000)
    interior: bool = False
    ventana: list[int] = Field(default_factory=list)
    input_hash: str = ""
    # Spec-820 S2: el prompt de la foto única de cada plantilla, escrito por la IA (o el fijo).
    # Spec-840: con la casilla, el de cada toma fiel y el pedido de cada «Parecida»
    # (`reimaginar_<variación>`) para reimaginar la escena
    fotos: dict[str, str] = Field(default_factory=dict)
    fotos_hash: str = ""


class ThumbnailImage(BaseModel):
    """Una de las 4 opciones."""

    template: str  # la plantilla (D21) o, con la casilla, la composición (Spec-840)
    file: str
    fused: bool = True


class TitleImage(BaseModel):
    """Spec-850: una imagen con texto (una copia de una de las 4)."""

    design: str
    template: str
    file: str
    text: str
    accent: list[int] = Field(default_factory=list)
    color: str
    lines: list[int]
    px: int
    x: int
    y: int
    place: int = 0  # cuál de los lugares posibles («Probar otro lugar»)


class Batch(BaseModel):
    """Una tanda de 4."""

    n: int
    seed: int
    color: Color
    tone: str
    images: list[ThumbnailImage] = Field(default_factory=list)
    seconds: float = 0.0
    created_at: datetime = Field(default_factory=now_argentina)
    titles: list[TitleImage] = Field(default_factory=list)  # Spec-850
    title_tried: str = ""  # el último texto que se intentó poner
    luz: dict[str, dict[str, int]] = Field(default_factory=dict)  # Spec-820: p5/p95/media


class Thumbnail(BaseModel):
    """La miniatura de una historia."""

    story_id: str
    input: ThumbnailInput = Field(default_factory=ThumbnailInput)
    parts: dict[str, Part] = Field(default_factory=dict)  # "personaje" | "escenario" | "importante"
    texts: ImageTexts | None = None  # T3.3: se reusa mientras no cambien las descripciones
    batches: list[Batch] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=now_argentina)

    @property
    def last_batch(self) -> Batch | None:
        return self.batches[-1] if self.batches else None
