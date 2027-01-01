"""La miniatura de una historia (Spec-790 §2.8, versión de hoy §10.7).

Una por historia: lo que cargó Yael, las piezas armadas (el personaje y el escenario, que se
reusan mientras no cambien el boceto ni la descripción) y las tandas de 4 opciones.
Los archivos viven en `miniaturas/<story_id>/`; acá solo los nombres.
"""

from datetime import datetime
from hashlib import sha256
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
    # Spec-970 D7: con qué encuadre se sacan las fotos ("" = con los dos) y, si hace falta otra
    # pose, con qué se arma ("" = lo decide el sistema)
    framing: Literal["", "1", "2"] = ""
    pose: Literal["", "dibujo", "muneco"] = ""

    def firma(self) -> str:
        """De qué depende el mockup, de lo que se escribe o se elige: si cambia, quedó viejo."""
        campos = (
            self.figure_description,
            self.figure_action,
            self.place_description,
            self.scene_text,
            self.light,
            str(self.en_su_lugar),
            self.pose,
        )
        return sha256("\0".join(campos).encode()).hexdigest()[:16]


class Part(BaseModel):
    """Una pieza armada (interna): el personaje con alfa o el escenario."""

    file: str
    input_hash: str
    seconds: float = 0.0


class ImageTexts(BaseModel):
    """Cómo es la figura, escrito por la IA en inglés y en positivo (D27). Lo de antes de la
    Spec-970 (la acción, el lugar, lo que tapa) se ignora al leer."""

    personaje: str = ""
    input_hash: str = ""


class Ficha(BaseModel):
    """Spec-970 D1: la escena en datos, para armar el mockup. Los nombres van en inglés: los busca
    SAM 3."""

    como: Literal["suelta", "abertura", "detras"] = "suelta"
    tapa: str = ""  # lo que la tapa, o la abertura por la que entra
    tapa_vertical: bool = False  # un tronco, una columna: hay una pose del banco para eso
    lado: Literal["izq", "centro", "der"] = "centro"
    distancia: Literal["cerca", "media", "lejos"] = "cerca"
    cabeza: list[str] = Field(default_factory=lambda: ["head"])  # y lo que lleva: las astas
    mano: str = "hand"
    brazo: str = ""  # si los brazos también pasaron por la abertura
    manos: int = 2
    sombra: bool = False  # el resto del cuerpo se ve como sombra en una tela
    niebla: bool = False  # D9: solo si ella la pide
    libre: str = ""  # lo del lugar que tiene que quedar entero


class Aviso(BaseModel):
    """Spec-970 D3: algo que se contradice en lo cargado, y qué hace el sistema."""

    tipo: str
    texto: str


class Scene(BaseModel):
    """Spec-960 D8: la escena que entendió la IA de los bocetos, los textos y la historia. Spec-970:
    también la ficha y los avisos."""

    entendi: str = ""
    miedo: str = ""
    accion: str = ""  # en inglés: qué hace y qué se ve
    lugar: str = ""  # en inglés
    ficha: Ficha = Field(default_factory=Ficha)
    avisos: list[Aviso] = Field(default_factory=list)
    input_hash: str = ""


class MockupData(BaseModel):
    """Spec-970 D7: los dos encuadres armados (`mockup/<n>.png`)."""

    camino: Literal["dibujo", "muneco"] = "dibujo"
    hay_muneco: bool = False  # se puede elegir entre su dibujo y el muñeco
    avisos: list[Aviso] = Field(default_factory=list)
    input_hash: str = ""
    firma: str = ""  # de qué campos salió (`ThumbnailInput.firma`)


class ThumbnailImage(BaseModel):
    """Una de las opciones."""

    template: str  # la plantilla (D21) o, con la casilla, la composición (Spec-840)
    file: str
    fused: bool = True
    nombre: str = ""  # Spec-960: el de la toma (vacío = el del catálogo)
    revisar: bool = False  # Spec-970 D6: ningún intento coincidió con el mockup
    elegida: bool = False  # Spec-990: «Me quedo con esta» (manda en la copia)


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
    elegida: bool = False  # Spec-990: elegirla lleva también su foto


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
    mockup: MockupData | None = None  # Spec-970
    batches: list[Batch] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=now_argentina)

    @property
    def last_batch(self) -> Batch | None:
        return self.batches[-1] if self.batches else None
