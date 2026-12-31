"""Lo que se guarda de un intro o un outro (Spec-830): en disco, al lado de sus archivos
(`data/<env>/calabaza/<narrative_id>/<cual>/estado.json`)."""

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, Field


def huella(*partes: object) -> str:
    return hashlib.sha256("\x1f".join(map(str, partes)).encode()).hexdigest()[:16]


class Oracion(BaseModel):
    texto: str
    hash: str  # del texto, la voz y el motor: la misma oración da el mismo WAV
    archivo: str  # voz/<hash>.wav
    dura: float


class Toma(BaseModel):
    semilla: int
    archivo: str  # tomas/<clave>_s<semilla>.mp4 (sin audio, como sale de LTX)
    ver: str  # tomas/<clave>_s<semilla>_ver.mp4 (con su tramo de voz, para mirarla)
    escala: float  # cuánto crece la cabeza entre el primer y el último cuadro
    sirve: bool  # no se corre ni se acerca (D18)
    pedida: bool = False  # la pidió Lucas con «Otra toma»: se muestra aunque no sirva
    segundos: float = 0.0  # de GPU
    violeta: bool = False  # la boca se enciende por dentro (Spec-910)


class TomasDeTramo(BaseModel):
    tomas: list[Toma] = Field(default_factory=list)
    elegida: int | None = None  # la semilla de «Me quedo con esta»
    probadas: int = 0  # semillas que probó «Armar las tomas» (hasta `intentos`)

    def sirven(self) -> int:
        return sum(1 for t in self.tomas if t.sirve)


class Tramo(BaseModel):
    n: int
    oracion: int
    desde_o: float  # dentro del WAV de su oración
    hasta_o: float
    desde: float  # en la voz entera
    dura: float  # con la pausa de después (o la cola, si es el último)
    texto: str
    plano: str
    pose: str
    clave: str  # la huella de lo que produce sus tomas (sin la semilla)
    movimiento: str = ""  # del banco (Spec-910); vacío en el método anterior
    segundo: float = 0.0  # el de su palabra fuerte


class Frase(BaseModel):
    """Un tramo de la voz y su movimiento (Spec-910 P4). Se conserva mientras no cambie la voz."""

    clave: str  # la huella de su pedazo de voz
    texto: str
    dura: float
    dichas: list[tuple[str, float, float]] = Field(default_factory=list)  # palabra, desde, hasta
    movimiento: str | None = None
    palabra: str = ""  # la fuerte: ahí cae el gesto
    segundo: float = 0.0


class Armado(BaseModel):
    firma: str  # lo que se eligió: si cambia, el armado queda desactualizado
    mp4: str
    zip: str
    segundos: float
    hecho: str


class Estado(BaseModel):
    texto: str = ""  # lo que decía la Calabaza cuando se hizo la voz
    voz: str = ""  # voz.wav
    voz_dura: float = 0.0
    voz_hash: str = ""
    oraciones: list[Oracion] = Field(default_factory=list)
    metodo: str = ""  # "banco": las tomas copian al muñeco (Spec-910); vacío, el de antes
    escuchadas: dict[str, list[tuple[str, float, float]]] = Field(default_factory=dict)
    frases: list[Frase] = Field(default_factory=list)
    tramos: list[Tramo] = Field(default_factory=list)
    tomas: dict[str, TomasDeTramo] = Field(default_factory=dict)  # clave → sus tomas
    armado: Armado | None = None

    @classmethod
    def leer(cls, carpeta: Path) -> "Estado":
        p = carpeta / "estado.json"
        return cls.model_validate_json(p.read_text(encoding="utf-8")) if p.exists() else cls()

    def guardar(self, carpeta: Path) -> None:
        carpeta.mkdir(parents=True, exist_ok=True)
        tmp = carpeta / "estado.json.tmp"
        tmp.write_text(
            json.dumps(self.model_dump(), ensure_ascii=False, indent=1), encoding="utf-8"
        )
        tmp.replace(carpeta / "estado.json")

    # ── lo que se muestra ────────────────────────────────────────────────────

    def de(self, tramo: Tramo) -> TomasDeTramo:
        return self.tomas.setdefault(tramo.clave, TomasDeTramo())

    def candidatas(self, tramo: Tramo, por_tramo: int) -> list[Toma]:
        """Las que ve Lucas, en el orden en que salieron: las que sirven de «Armar las tomas»
        (si no llegan a `por_tramo`, las mejores que no sirven, con su nota), las que pidió con
        «Otra toma» y la elegida. Pedir otra solo suma: nunca saca una que ya veía."""
        d = self.tomas.get(tramo.clave, TomasDeTramo())
        auto = [t for t in d.tomas if not t.pedida]
        vistas = [t for t in auto if t.sirve]
        if len(vistas) < por_tramo:
            resto = sorted((t for t in auto if not t.sirve), key=lambda t: abs(t.escala - 1))
            vistas += resto[: por_tramo - len(vistas)]
        vistas += [t for t in d.tomas if t.pedida or t.semilla == d.elegida]
        return [t for t in d.tomas if t in vistas]

    def elegida(self, tramo: Tramo) -> Toma | None:
        d = self.tomas.get(tramo.clave)
        if d is None or d.elegida is None:
            return None
        return next((t for t in d.tomas if t.semilla == d.elegida), None)

    def faltan_tomas(self, por_tramo: int, intentos: int) -> list[Tramo]:
        """Los tramos a los que «Armar las tomas» todavía les debe algo: menos de `por_tramo`
        que sirven y quedan semillas por probar."""
        out = []
        for t in self.tramos:
            d = self.tomas.get(t.clave, TomasDeTramo())
            if d.sirven() < por_tramo and d.probadas < intentos:
                out.append(t)
        return out

    def faltan_elegir(self) -> list[Tramo]:
        return [t for t in self.tramos if self.elegida(t) is None]

    def firma(self, titulo: str) -> str:
        partes = [titulo, self.voz_hash]
        for t in self.tramos:
            elegida = self.elegida(t)
            partes.append(f"{t.clave}:{elegida.semilla if elegida else '-'}")
        return huella(*partes)
