"""Spec-830: el video de la Calabaza en «Para el video» → «La calabaza» (lo guía Lucas).

Solo lectura y elegir: la voz, las tomas y el armado son pasos del job `calabaza_video`
(`POST /stories/{id}/jobs`), nunca los arranca un GET (Spec-460)."""

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.application.services.calabaza import voz
from src.application.services.calabaza.config import CUALES, config
from src.application.services.calabaza.estado import Estado
from src.application.services.calabaza.servicio import estimar, leer_estado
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


def _cual(cual: str) -> str:
    if cual not in CUALES:
        raise HTTPException(status_code=404, detail=message("calabaza.cual_invalido"))
    return cual


def _url(narrative_id: str, cual: str, ruta: str) -> str:
    return f"/api/v1/generated-narratives/{narrative_id}/calabaza/{cual}/archivos/{ruta}"


def vista(narrative_id: str, cual: str, texto: str, titulo: str, estado: Estado) -> dict:
    """Lo que ve Lucas de un intro o un outro."""
    cfg = config()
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
                "tomas": [
                    {
                        "semilla": x.semilla,
                        "url": _url(narrative_id, cual, x.ver),
                        "sirve": x.sirve,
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
            "zip": _url(narrative_id, cual, estado.armado.zip),
            "segundos": estado.armado.segundos,
            "hecho": estado.armado.hecho,
            "al_dia": al_dia and estado.armado.firma == estado.firma(titulo),
        }
    faltan = estado.faltan_tomas(cfg.tomas.por_tramo, cfg.tomas.intentos) if al_dia else []
    return {
        "cual": cual,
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
        "estimado": {p: estimar(p, texto, estado, cfg) for p in ("voz", "tomas", "toma", "armar")},
    }


@router.get("/generated-narratives/{narrative_id}/calabaza")
async def get_calabaza(narrative_id: str) -> dict:
    narrative, script = await _cargar(narrative_id)
    activo = await SQLJobRepository().get_active_for_story(narrative.story_template_id)
    return {
        "story_id": str(narrative.story_template_id),
        "trabajando": activo is not None,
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


@router.put("/generated-narratives/{narrative_id}/calabaza/{cual}/tramos/{n}/elegida")
async def elegir(narrative_id: str, cual: str, n: int, body: Eleccion) -> dict:
    """«Me quedo con esta»: marca la toma del tramo. No borra ni reemplaza ninguna."""
    narrative, script = await _cargar(narrative_id)
    _cual(cual)
    activo = await SQLJobRepository().get_active_for_story(narrative.story_template_id)
    if activo is not None:
        raise HTTPException(
            status_code=409,
            detail=message("api.ia_trabajando"),
            headers={"X-Job-Id": str(activo.id)},
        )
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
