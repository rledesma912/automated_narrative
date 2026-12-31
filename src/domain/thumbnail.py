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
    # Spec-890 D4: «¿De dónde viene la luz?» (una clave de `luces` en arte.yaml; una que ya no
    # existe vale la primera)
    light: str = "oscuro"
    # Spec-960 D9: la escena contada por ella ("" = vale lo que entendió la IA)
    scene_text: str = ""


class Part(BaseModel):
    """Una pieza armada (interna): el personaje con alfa o el escenario."""

    file: str
    input_hash: str
    seconds: float = 0.0


class ImageTexts(BaseModel):
    """Lo que escribe la IA, en inglés y en positivo (D27). Lo de antes de la Spec-890 (el
    escenario, la relación, los prompts de la foto) se ignora al leer."""

    personaje: str = ""
    # Spec-840: lo que hace, en inglés y en positivo (lo que se ve y lo que queda tapado)
    accion: str = ""
    # Spec-890: desde dónde se ve el lugar y qué hay (sin luz ni niebla)
    lugar: str = ""
    input_hash: str = ""
    # Spec-890 P1: las cosas que nombró la IA en el boceto del lugar (las que SAM encontró) y los
    # números (desde 1) de las que tapan a la figura
    cosas: list[str] = Field(default_factory=list)
    tapan: list[int] = Field(default_factory=list)
    tapa_hash: str = ""


class Shot(BaseModel):
    """Spec-960 D10: otra mirada de la misma escena, que propone la IA."""

    nombre: str = ""
    pedido: str = ""  # en inglés


class Scene(BaseModel):
    """Spec-960 D8: la escena que entendió la IA de los bocetos, los textos y la historia."""

    entendi: str = ""
    miedo: str = ""
    ambiente: str = ""  # en inglés: va en el pedido de todas las fotos
    tomas: list[Shot] = Field(default_factory=list)
    input_hash: str = ""


class ThumbnailImage(BaseModel):
    """Una de las 5 opciones."""

    template: str  # la plantilla (D21) o, con la casilla, la composición (Spec-840)
    file: str
    fused: bool = True
    nombre: str = ""  # Spec-960: el de la toma (vacío = el del catálogo)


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
    revisar: bool = False  # Spec-950: no había lugar bueno, puede tapar algo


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
    scene: Scene | None = None  # Spec-960: se reusa mientras no cambie lo que lee
    batches: list[Batch] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=now_argentina)

    @property
    def last_batch(self) -> Batch | None:
        return self.batches[-1] if self.batches else None
