"""Spec-830: el video de la Calabaza en «Para el video» → «La calabaza» (lo guía Lucas).

Solo lectura y elegir: la voz, las tomas y el armado son pasos del job `calabaza_video`
(`POST /stories/{id}/jobs`), nunca los arranca un GET (Spec-460)."""

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.application.services.calabaza import voz
from src.application.services.calabaza.banco import banco
from src.application.services.calabaza.config import CUALES, carpeta_de, config
from src.application.services.calabaza.estado import Estado
from src.application.services.calabaza.movimientos import posibles
from src.application.services.calabaza.servicio import (
    cambiar_movimiento,
    estimar,
    leer_estado,
)
from src.application.services.calabaza.situacion import situacion, trabajo
from src.config import settings
from src.infrastructure.database.repositories import (
    SQLGeneratedNarrativeRepository,
    SQLJobRepository,
    SQLVideoScriptRepository,
)
from src.messages import message

router = APIRouter(tags=["Calabaza"])

_TIPOS = {".wav": "audio/wav", ".mp4": "video/mp4", ".zip": "application/zip"}


class Eleccion(BaseModel):
    semilla: int


class Cambio(BaseModel):
    movimiento: str


async def _cargar(narrative_id: str):
    try:
        nid = UUID(narrative_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de narrativa inválido") from None
    narrative = await SQLGeneratedNarrativeRepository().get_by_id(nid)
    script = await SQLVideoScriptRepository().get_by_narrative(nid) if narrative else None
    if script is None:
        raise HTTPException(status_code=404, detail=message("calabaza.sin_paquete"))
    return narrative, script


async def _sin_trabajo(story_id: UUID) -> None:
    activo = await SQLJobRepository().get_active_for_story(story_id)
    if activo is not None:
        raise HTTPException(
            status_code=409,
            detail=message("api.ia_trabajando"),
            headers={"X-Job-Id": str(activo.id)},
        )


def _cual(cual: str) -> str:
    if cual not in CUALES:
        raise HTTPException(status_code=404, detail=message("calabaza.cual_invalido"))
    return cual


def _url(narrative_id: str, cual: str, ruta: str) -> str:
    return f"/api/v1/generated-narratives/{narrative_id}/calabaza/{cual}/archivos/{ruta}"


def _movimiento(clave: str) -> dict:
    m = banco().movimientos[clave]
    return {
        "clave": clave,
        "nombre": m.nombre,
        "uso": m.uso,
        "vista": f"/api/v1/calabaza/movimientos/{clave}.mp4",
    }


def vista(narrative_id: str, cual: str, texto: str, titulo: str, estado: Estado) -> dict:
    """Lo que ve Lucas de un intro o un outro."""
    cfg = config().para(estado.metodo)
    fichas = banco().movimientos
    al_dia = voz.al_dia(estado, texto)
    tramos = []
    for t in estado.tramos if al_dia else []:
        elegida = estado.elegida(t)
        tramos.append(
            {
                "n": t.n,
                "texto": t.texto,
                "plano": t.plano,
                "pose": t.pose,
                "dura": t.dura,
                "elegida": elegida.semilla if elegida else None,
                # Spec-910: qué hace en esta frase y cuáles podría hacer (vacío en el método anterior).
                "movimiento": _movimiento(t.movimiento) if t.movimiento else None,
                "posibles": posibles(t.plano, t.dura) if t.movimiento else [],
                "tomas": [
                    {
                        "semilla": x.semilla,
                        "url": _url(narrative_id, cual, x.ver),
                        "sirve": x.sirve,
                        "violeta": x.violeta,
                        "escala": x.escala,
                    }
                    for x in estado.candidatas(t, cfg.tomas.por_tramo)
                ],
            }
        )
    armado = None
    if estado.armado is not None:
        armado = {
            "mp4": _url(narrative_id, cual, estado.armado.mp4),
            # Spec-990: una copia restaurada viene sin el ZIP; se hace con «Armarlo de nuevo».
            "zip": _url(narrative_id, cual, estado.armado.zip)
            if (carpeta_de(narrative_id, cual) / estado.armado.zip).is_file()
            else None,
            "segundos": estado.armado.segundos,
            "hecho": estado.armado.hecho,
            "al_dia": al_dia and estado.armado.firma == estado.firma(titulo),
        }
    faltan = estado.faltan_tomas(cfg.tomas.por_tramo, cfg.tomas.intentos) if al_dia else []
    return {
        "cual": cual,
        # Spec-900: en qué anda y qué paso sigue, igual en todas las pantallas.
        "situacion": situacion(
            estado, texto, titulo, por_tramo=cfg.tomas.por_tramo, intentos=cfg.tomas.intentos
        ).model_dump(),
        "hay_texto": bool(texto.strip()),
        "hay_voz": bool(estado.voz),
        "texto_al_dia": al_dia,
        "voz": _url(narrative_id, cual, estado.voz) if al_dia else None,
        "voz_segundos": estado.voz_dura if al_dia else None,
        "tramos": tramos,
        "tramos_sin_tomas": sum(1 for t in tramos if not t["tomas"]),
        "faltan_tomas": len(faltan),
        "faltan_elegir": len(estado.faltan_elegir()) if al_dia else None,
        "tomas_hechas": sum(len(d.tomas) for d in estado.tomas.values()),
        "armado": armado,
        "metodo": estado.metodo,
        "movimientos": [_movimiento(k) for k in fichas] if estado.metodo == "banco" else [],
        "estimado": {p: estimar(p, texto, estado, cfg) for p in ("voz", "tomas", "toma", "armar")},
    }


@router.get("/generated-narratives/{narrative_id}/calabaza")
async def get_calabaza(narrative_id: str) -> dict:
    narrative, script = await _cargar(narrative_id)
    activo = await SQLJobRepository().get_active_for_story(narrative.story_template_id)
    return {
        "story_id": str(narrative.story_template_id),
        "trabajando": activo is not None,
        "trabajo": trabajo(activo),
        **{
            cual: vista(
                narrative_id,
                cual,
                getattr(script.calabaza, cual),
                narrative.title,
                leer_estado(narrative_id, cual)[0],
            )
            for cual in CUALES
        },
    }


@router.get("/calabaza/movimientos/{clave}.mp4")
async def vista_previa(clave: str) -> FileResponse:
    """Spec-910: cómo es un movimiento, con el muñeco."""
    ruta = Path(settings.banco_dir) / "calabaza" / "movimientos" / f"{clave}.mp4"
    if clave not in banco().movimientos or not ruta.exists():
        raise HTTPException(status_code=404, detail=message("calabaza.movimiento_invalido"))
    return FileResponse(ruta, media_type="video/mp4", headers={"Cache-Control": "max-age=3600"})


@router.put("/generated-narratives/{narrative_id}/calabaza/{cual}/tramos/{n}/movimiento")
async def cambiar(narrative_id: str, cual: str, n: int, body: Cambio) -> dict:
    """«Cambiar» (Spec-910): otro movimiento para la frase. Solo esa pierde su toma elegida."""
    narrative, script = await _cargar(narrative_id)
    _cual(cual)
    await _sin_trabajo(narrative.story_template_id)
    texto = getattr(script.calabaza, cual)
    estado, carpeta = leer_estado(narrative_id, cual)
    if not voz.al_dia(estado, texto):
        raise HTTPException(status_code=409, detail=message("calabaza.texto_cambio"))
    try:
        cambiar_movimiento(estado, n, body.movimiento, cual, carpeta)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    estado.guardar(carpeta)
    return vista(narrative_id, cual, texto, narrative.title, estado)


@router.put("/generated-narratives/{narrative_id}/calabaza/{cual}/tramos/{n}/elegida")
async def elegir(narrative_id: str, cual: str, n: int, body: Eleccion) -> dict:
    """«Me quedo con esta»: marca la toma del tramo. No borra ni reemplaza ninguna."""
    narrative, script = await _cargar(narrative_id)
    _cual(cual)
    await _sin_trabajo(narrative.story_template_id)
    estado, carpeta = leer_estado(narrative_id, cual)
    tramo = next((t for t in estado.tramos if t.n == n), None)
    if tramo is None:
        raise HTTPException(status_code=404, detail=message("calabaza.tramo_inexistente", n=n))
    d = estado.de(tramo)
    if not any(t.semilla == body.semilla for t in d.tomas):
        raise HTTPException(status_code=404, detail=message("calabaza.toma_inexistente"))
    d.elegida = body.semilla
    estado.guardar(carpeta)
    return vista(narrative_id, cual, getattr(script.calabaza, cual), narrative.title, estado)


@router.get("/generated-narratives/{narrative_id}/calabaza/{cual}/archivos/{ruta:path}")
async def archivo(narrative_id: str, cual: str, ruta: str) -> FileResponse:
    """La voz, las tomas para mirar y lo armado (solo lo de esa carpeta)."""
    _cual(cual)
    try:
        UUID(narrative_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de narrativa inválido") from None
    _, carpeta = leer_estado(narrative_id, cual)
    base = carpeta.resolve()
    pedido = (carpeta / ruta).resolve()
    if base not in pedido.parents or pedido.suffix not in _TIPOS or not pedido.exists():
        raise HTTPException(status_code=404, detail=message("calabaza.sin_armado"))
    descarga = pedido.suffix == ".zip" or ruta.startswith("armado/")
    return FileResponse(
        pedido,
        media_type=_TIPOS[pedido.suffix],
        filename=Path(pedido).name if descarga else None,
        content_disposition_type="attachment" if pedido.suffix == ".zip" else "inline",
        headers={"Cache-Control": "no-store"},
    )
