"""Qué dice el inicio sobre la copia (Spec-990 §4.1).

El sitio no llega al otro disco: deja un pedido (`pedido.json`) y la PC lo atiende
(`scripts/respaldo/respaldo.py atender`), que cuenta en qué anda en `estado.json`. Acá se leen los
dos y se decide qué mostrar. Lo usan la página, los avisos en vivo y el botón.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel

from src.messages import message
from src.utils.timezone import ARGENTINA_TZ, now_argentina

ES_HORA = timedelta(days=7)
TARDE = timedelta(days=10)  # acá la PC la hace sola (`SOLA_A_LOS_DIAS` en respaldo.py)
SE_CUENTA = timedelta(hours=24)  # cuánto se ve cómo terminó la última
SIN_RESPUESTA = timedelta(seconds=60)
COLGADA = timedelta(minutes=50)  # espera a la IA hasta 40
PASOS = ("esperando", "juntando", "comprobando", "guardando")


class Aviso(BaseModel):
    # nada | toca | en_curso | hecha | otro_lado | fallo
    clave: str = "nada"
    texto: str = ""
    boton: str = ""  # el rótulo de «Hacer la copia»; vacío = no va
    id: str = ""  # de qué copia habla: lo que alguien cierra no vuelve
    pedido: str = ""  # quién la pidió lo sabe solo su navegador
    texto_propio: str = ""  # lo que lee quien la pidió
    de_fondo: bool = False  # nadie la pidió: se cuenta solo a quien estaba viendo el aviso


def _leer(ruta: Path) -> dict:
    try:
        datos = json.loads(ruta.read_text("utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def _fecha(valor: object) -> datetime | None:
    try:
        d = datetime.fromisoformat(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return d.astimezone(ARGENTINA_TZ) if d.tzinfo else d.replace(tzinfo=ARGENTINA_TZ)


def _cuando(d: datetime, ahora: datetime) -> str:
    dias = (ahora.date() - d.date()).days
    clave = {0: "hoy", 1: "ayer"}.get(dias, "el_dia")
    return message(f"respaldo.{clave}", hora=d.strftime("%H:%M"), dia=d.strftime("%d/%m"))


def _hecha(estado: dict, buena: datetime, ahora: datetime) -> Aviso:
    por = estado.get("por", "")
    cuando = _cuando(buena, ahora)
    clave = {"pedido": "ya_la_hizo_alguien", "sola": "se_hizo_sola"}.get(por, "ya_esta_hecha")
    mb = max(1, round(estado.get("bytes", 0) / 2**20))
    return Aviso(
        clave="hecha",
        texto=message(f"respaldo.{clave}", cuando=cuando),
        texto_propio=message("respaldo.lista", mb=mb),
        id=str(estado.get("ultima_buena", "")),
        pedido=estado.get("pedido", ""),
        de_fondo=por != "pedido",
    )


def mirar(carpeta: Path, ahora: datetime | None = None) -> Aviso:
    """`carpeta` es `data/<env>/respaldo`."""
    ahora = ahora or now_argentina()
    estado = _leer(carpeta / "estado.json")
    if not estado:
        return Aviso()  # dev, o sin instalar
    hacer = message("respaldo.boton_hacer")
    de_nuevo = message("respaldo.boton_de_nuevo")

    if (carpeta / "pedido.json").exists():
        pedido = _leer(carpeta / "pedido.json")
        pedida = _fecha(pedido.get("pedida"))
        if pedida and ahora - pedida < SIN_RESPUESTA:
            return Aviso(clave="en_curso", texto=message("respaldo.paso_pedida"))
        if estado.get("paso") not in PASOS:
            return Aviso(
                clave="fallo", texto=message("respaldo.nadie_atiende"), boton=de_nuevo, id="pc"
            )
    desde = _fecha(estado.get("paso_desde"))
    if estado.get("paso") in PASOS and desde and ahora - desde < COLGADA:
        return Aviso(clave="en_curso", texto=message(f"respaldo.paso_{estado['paso']}"))

    buena, intento = _fecha(estado.get("ultima_buena")), _fecha(estado.get("intento"))
    reciente = intento is not None and ahora - intento < SE_CUENTA
    despues_de_la_buena = buena is None or (intento is not None and intento > buena)
    if reciente and despues_de_la_buena:
        if estado.get("resultado") == "fallo":
            return Aviso(
                clave="fallo",
                texto=message("respaldo.fallo", motivo=estado.get("motivo", "")),
                boton=de_nuevo,
                id=str(estado["intento"]),
            )
        if estado.get("resultado") == "en_otro_lado":
            return Aviso(
                clave="otro_lado",
                texto=message("respaldo.quedo_aca"),
                boton=de_nuevo,
                id=str(estado["intento"]),
            )
    if buena and ahora - buena < SE_CUENTA:
        return _hecha(estado, buena, ahora)
    if buena and ahora - buena < ES_HORA:
        return Aviso()
    atiende = "atiende" in estado  # sin el horario prendido, el botón no haría nada
    if not atiende and buena and ahora - buena < TARDE:
        return Aviso()
    return Aviso(
        clave="toca",
        texto=message("respaldo.es_hora", dias=(ahora - buena).days)
        if buena
        else message("respaldo.ninguna"),
        boton=hacer if atiende else "",
        id="toca",
    )


def pedir(carpeta: Path, ahora: datetime | None = None) -> Aviso:
    """El botón. Si ya se está haciendo o alguien la hizo, no se hace otra: se lo cuenta."""
    ahora = ahora or now_argentina()
    aviso = mirar(carpeta, ahora)
    if aviso.clave in ("en_curso", "hecha"):
        return aviso
    estado = _leer(carpeta / "estado.json")
    buena = _fecha(estado.get("ultima_buena"))
    if aviso.clave == "nada":
        # La página era vieja: la hicieron hace unos días.
        return (
            _hecha(estado, buena, ahora).model_copy(update={"de_fondo": False}) if buena else aviso
        )
    nuevo = uuid.uuid4().hex
    tmp = carpeta / f".pedido-{nuevo}"
    tmp.write_text(json.dumps({"id": nuevo, "pedida": ahora.isoformat()}), "utf-8")
    tmp.replace(carpeta / "pedido.json")
    return mirar(carpeta, ahora).model_copy(update={"pedido": nuevo})
