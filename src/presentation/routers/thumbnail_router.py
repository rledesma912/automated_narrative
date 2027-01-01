"""API de las miniaturas (Spec-790 §10.7).

- `GET /stories/{id}/thumbnail`: lo cargado (con lo que propone la historia si está vacío), las
  piezas, las tandas, el tono que propone el lugar y el catálogo de tonos.
- `PUT /stories/{id}/thumbnail`: guarda los campos (autoguardado). Si cambian el color o el
  tono y hay una tanda, la recolorea sin GPU.
- `POST /stories/{id}/thumbnail/sketches/{personaje|escenario}`: sube un boceto (PNG o JPG).
- `POST /stories/{id}/thumbnail/titles` (pone el texto, Spec-850) y `…/titles/{diseño}/next`.
- `GET …/titles/{diseño}/text.png` (el texto solo) y `PUT …/titles/{diseño}` (Spec-950: «Acomodar»).
- `GET …/mockup/{1|2}.png` (Spec-970: la maqueta de cada encuadre).
- `GET …/images/{tanda}/{opcion}/{sin_color.png|clara.jpg}` (Spec-960: para editar).
- `GET /stories/{id}/thumbnail/sketches/{tipo}.png` y `…/images/{tanda}/{opcion}.jpg`.
"""

from __future__ import annotations

import asyncio
import io
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from src.application.services.miniatura import titulo
from src.application.services.miniatura.arnes import carpeta_de, recolorear
from src.application.services.miniatura.arte import arte
from src.domain.thumbnail import Color, Figura, Thumbnail, ThumbnailInput
from src.infrastructure.database.repositories import (
    SQLJobRepository,
    SQLStoryRepository,
    SQLThumbnailRepository,
)
from src.messages import message
from src.presentation import thumbnail_jobs

router = APIRouter(tags=["thumbnail"])

MAX_BOCETO = 20 * 2**20
MAX_TEXTO = 60  # Spec-850
# Spec-960 D11: lo que se baja para editar → cómo termina su archivo
PARA_EDITAR = {"sin_color.png": "_sin_color.png", "clara.jpg": "_clara.jpg"}


class ThumbnailUpdate(BaseModel):
    figure: Figura | None = None
    figure_description: str | None = None
    place_description: str | None = None
    color: Color | None = None
    tone: str | None = None
    figure_action: str | None = None  # Spec-840: «¿Qué está haciendo?»
    en_su_lugar: bool | None = None  # Spec-840: «Lo dibujé en el lugar donde va»
    title_text: str | None = None  # Spec-850
    title_accent: list[int] | None = None
    title_color: str | None = None
    light: str | None = None  # Spec-890 D4: «¿De dónde viene la luz?»
    scene_text: str | None = None  # Spec-960 D9: «La escena»
    framing: Literal["", "1", "2"] | None = None  # Spec-970 D7: con qué encuadre
    pose: Literal["", "dibujo", "muneco"] | None = None


class TitlePlace(BaseModel):
    """Spec-950 D3: dónde y cómo quedó el texto en «Acomodar»."""

    template: str
    lines: list[int]
    px: int
    x: int
    y: int


async def _story_or_404(story_id: str):
    try:
        story = await SQLStoryRepository().get_by_id(UUID(story_id))
    except ValueError:
        story = None
    if story is None:
        raise HTTPException(
            status_code=404, detail=message("miniatura.historia_no_encontrada", story_id=story_id)
        )
    return story


def _propuesta(story) -> ThumbnailInput:
    """Sin nada cargado: la entidad (si la hay) y el primer lugar de la historia (Spec-710)."""
    entidad = story.entities[0] if getattr(story, "entities", None) else None
    figura = "entidad" if entidad else "protagonista"
    desc = ""
    if entidad:
        desc = " ".join(x for x in (entidad.description, entidad.manifestations) if x).strip()
    lugar = ""
    if getattr(story, "scenarios", None):
        s = story.scenarios[0]
        lugar = " ".join(x for x in (s.name, s.description) if x).strip()
    return ThumbnailInput(figure=figura, figure_description=desc, place_description=lugar)


async def _thumb(story) -> Thumbnail:
    repo = SQLThumbnailRepository()
    thumb = await repo.get(story.id)
    if thumb is None:
        thumb = Thumbnail(story_id=str(story.id), input=_propuesta(story))
    return thumb


def _vista(thumb: Thumbnail) -> dict:
    a = arte()
    data = thumb.model_dump(mode="json")
    data["tono_propuesto"] = a.tono_del_lugar(thumb.input.place_description)
    data["tono_efectivo"] = a.tono_valido(thumb.input.tone, thumb.input.place_description)
    data["tonos"] = [{"id": k, "nombre": t.nombre} for k, t in a.tonos.items()]
    data["luces"] = [{"id": k, "nombre": x.nombre, "ayuda": x.ayuda} for k, x in a.luces.items()]
    data["luz_efectiva"] = a.luz_valida(thumb.input.light)
    # Spec-970: con algo cambiado después, la maqueta es la de antes
    if thumb.mockup:
        data["mockup"]["viejo"] = thumb.mockup.firma != thumb.input.firma()
    data["plantillas"] = [{"id": k, "nombre": n} for k, n in a.nombres().items()]
    data["titulo"] = {
        "palabras": thumb.input.title_text.split(),
        "acento": titulo.acento(thumb.input, a),
        "color": titulo.color(thumb.input, a),
        "colores": [{"id": k, "nombre": n} for k, n in a.titulo.nombres_colores.items()],
        "disenos": {k: d.nombre for k, d in a.titulo.disenos.items()},
        "maximo": MAX_TEXTO,
        # Spec-950: lo que necesita «Acomodar»
        "cuadro": [a.lienzo.ancho, a.lienzo.alto],
        "duracion": a.titulo.duracion,
        "aire": titulo.AIRE,
        "letra": a.titulo.letra_a_mano,
        "renglones": a.titulo.renglones_a_mano,
    }
    if thumb.last_batch:
        tanda = carpeta_de(thumb.story_id) / f"tanda_{thumb.last_batch.n}"
        for img in data["batches"][-1]["images"]:  # Spec-960 D11: lo que hay para editar
            for clave, sufijo in PARA_EDITAR.items():
                img[clave.split(".")[0]] = (tanda / f"{img['template']}{sufijo}").exists()
        for t in data["batches"][-1]["titles"]:
            t["cortes"] = titulo.cortes_a_mano(t["text"], a)
    return data


async def _comfy_disponible() -> bool:
    """§2.6: si la compu que hace las imágenes no responde, la página lo avisa antes."""
    try:
        await asyncio.wait_for(thumbnail_jobs.comfy_client().vram_libre_mb(), timeout=3)
        return True
    except Exception:  # noqa: BLE001 — apagada, sin red o respuesta rara: no está disponible
        return False


@router.get("/stories/{story_id}/thumbnail")
async def get_thumbnail(story_id: str):
    story = await _story_or_404(story_id)
    vista = _vista(await _thumb(story))
    vista["comfy_disponible"] = await _comfy_disponible()
    return vista


@router.put("/stories/{story_id}/thumbnail")
async def put_thumbnail(story_id: str, body: ThumbnailUpdate):
    story = await _story_or_404(story_id)
    if body.title_text is not None and len(body.title_text.strip()) > MAX_TEXTO:
        raise HTTPException(
            status_code=422, detail=message("miniatura.texto_largo", maximo=MAX_TEXTO)
        )
    if body.light is not None and body.light not in arte().luces:
        raise HTTPException(status_code=422, detail=message("miniatura.luz_inexistente"))
    thumb = await _thumb(story)
    texto_antes = thumb.input.title_text
    antes = (thumb.input.color, thumb.input.tone, thumb.input.place_description)
    cambios = body.model_dump(exclude_none=True)
    thumb.input = thumb.input.model_copy(update=cambios)
    if thumb.input.title_text.split() != texto_antes.split() and body.title_accent is None:
        thumb.input.title_accent = None  # otras palabras: vuelve la que propone el sistema
    if body.title_accent is not None or body.title_color is not None:
        if await SQLJobRepository().get_active_for_story(story.id) is None:
            titulo.redibujar(thumb, carpeta_de(str(story.id)))
    if (
        antes != (thumb.input.color, thumb.input.tone, thumb.input.place_description)
        and thumb.last_batch
    ):
        if await SQLJobRepository().get_active_for_story(story.id) is None:
            recolorear(thumb, carpeta_de(str(story.id)))
    await SQLThumbnailRepository().save(thumb)
    return _vista(thumb)


async def _para_el_texto(story_id: str):
    story = await _story_or_404(story_id)
    if await SQLJobRepository().get_active_for_story(story.id) is not None:
        raise HTTPException(status_code=409, detail=message("miniatura.armando"))
    thumb = await _thumb(story)
    if thumb.last_batch is None:
        raise HTTPException(status_code=422, detail=message("miniatura.falta_la_tanda"))
    return story, thumb


@router.post("/stories/{story_id}/thumbnail/titles")
async def put_titles(story_id: str):
    """Spec-850: pone el texto en dos de las opciones (copias). Spec-950: siempre
    se pone; si puede tapar algo, viene con `revisar`."""
    story, thumb = await _para_el_texto(story_id)
    if not thumb.input.title_text.strip():
        raise HTTPException(status_code=422, detail=message("miniatura.falta_el_texto"))
    await asyncio.to_thread(titulo.poner, thumb, carpeta_de(str(story.id)))
    await SQLThumbnailRepository().save(thumb)
    return _vista(thumb)


@router.get("/stories/{story_id}/thumbnail/titles/{diseno}/text.png")
async def get_title_text(
    story_id: str, diseno: str, renglones: str = Query(max_length=40), px: int = Query()
):
    """Spec-950 D5: el texto puesto, transparente, con esos renglones y ese tamaño."""
    a = arte()
    thumb = await _thumb(await _story_or_404(story_id))
    titulos = thumb.last_batch.titles if thumb.last_batch else []
    t = next((t for t in titulos if t.design == diseno), None)
    if t is None:
        raise HTTPException(status_code=404, detail=message("miniatura.no_existe"))
    lines = [int(n) for n in renglones.split(",") if n.isdigit()]
    minimo, maximo = a.titulo.letra_a_mano
    if 0 in lines or sum(lines) != len(titulo.palabras(t.text)) or not minimo <= px <= maximo:
        raise HTTPException(status_code=422, detail=message("miniatura.texto_no_va"))
    im = titulo.pieza(t.model_copy(update={"lines": lines, "px": px}), a)
    out = io.BytesIO()
    im.save(out, "PNG")
    return Response(out.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


@router.put("/stories/{story_id}/thumbnail/titles/{diseno}")
async def place_title(story_id: str, diseno: str, body: TitlePlace):
    """Spec-950 D3: el texto donde lo puso la persona."""
    story, thumb = await _para_el_texto(story_id)
    minimo, maximo = arte().titulo.letra_a_mano
    carpeta = carpeta_de(str(story.id))
    if not minimo <= body.px <= maximo or not await asyncio.to_thread(
        titulo.acomodar, thumb, carpeta, diseno, **body.model_dump()
    ):
        raise HTTPException(status_code=422, detail=message("miniatura.texto_no_va"))
    await SQLThumbnailRepository().save(thumb)
    return _vista(thumb)


@router.post("/stories/{story_id}/thumbnail/titles/{diseno}/next")
async def next_title(story_id: str, diseno: str):
    """Spec-850 D4: «Probar otro lugar»."""
    story, thumb = await _para_el_texto(story_id)
    if not await asyncio.to_thread(titulo.otro_lugar, thumb, carpeta_de(str(story.id)), diseno):
        raise HTTPException(status_code=404, detail=message("miniatura.no_existe"))
    await SQLThumbnailRepository().save(thumb)
    return _vista(thumb)


@router.post("/stories/{story_id}/thumbnail/sketches/{tipo}")
async def upload_sketch(
    story_id: str, tipo: Literal["personaje", "escenario"], file: UploadFile = File(...)
):
    story = await _story_or_404(story_id)
    datos = await file.read()
    if len(datos) > MAX_BOCETO:
        raise HTTPException(status_code=422, detail=message("miniatura.boceto_invalido"))
    try:
        im = Image.open(io.BytesIO(datos))
        im.load()
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=422, detail=message("miniatura.boceto_invalido")) from None
    thumb = await _thumb(story)
    carpeta = carpeta_de(str(story.id))
    (carpeta / "bocetos").mkdir(parents=True, exist_ok=True)
    nombre = f"bocetos/{tipo}.png"
    im.convert("RGB").save(carpeta / nombre)
    if tipo == "personaje":
        thumb.input.character_sketch = nombre
    else:
        thumb.input.scene_sketch = nombre
    thumb.mockup = None  # era de otro dibujo
    await SQLThumbnailRepository().save(thumb)
    return _vista(thumb)


@router.get("/stories/{story_id}/thumbnail/sketches/{tipo}.png")
async def get_sketch(story_id: str, tipo: Literal["personaje", "escenario"]):
    ruta = carpeta_de(story_id) / "bocetos" / f"{tipo}.png"
    if not ruta.exists():
        raise HTTPException(status_code=404, detail=message("miniatura.no_existe"))
    return FileResponse(ruta, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/stories/{story_id}/thumbnail/mockup/{encuadre}.png")
async def get_mockup(story_id: str, encuadre: Literal["1", "2"]):
    """Spec-970 D7: cómo se va a acomodar la escena, antes de la foto."""
    ruta = carpeta_de(story_id) / "mockup" / f"{encuadre}.png"
    if not ruta.exists():
        raise HTTPException(status_code=404, detail=message("miniatura.no_existe"))
    return FileResponse(ruta, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/stories/{story_id}/thumbnail/images/{tanda}/{plantilla}.jpg")
async def get_image(story_id: str, tanda: int, plantilla: str):
    a = arte()
    if plantilla not in {*a.nombres(), *(f"titulo_{d}" for d in a.titulo.disenos)}:
        raise HTTPException(status_code=404, detail=message("miniatura.no_existe"))
    ruta = carpeta_de(story_id) / f"tanda_{tanda}" / f"{plantilla}.jpg"
    if not ruta.exists():
        raise HTTPException(status_code=404, detail=message("miniatura.no_existe"))
    return FileResponse(ruta, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/stories/{story_id}/thumbnail/images/{tanda}/{plantilla}/{version}")
async def get_image_to_edit(story_id: str, tanda: int, plantilla: str, version: str):
    """Spec-960 D11: la foto sin color y la más clara."""
    ruta = None
    if plantilla in arte().nombres() and version in PARA_EDITAR:
        ruta = carpeta_de(story_id) / f"tanda_{tanda}" / f"{plantilla}{PARA_EDITAR[version]}"
    if ruta is None or not ruta.exists():
        raise HTTPException(status_code=404, detail=message("miniatura.no_existe"))
    tipo = "image/png" if version.endswith("png") else "image/jpeg"
    return FileResponse(ruta, media_type=tipo, headers={"Cache-Control": "no-store"})


@router.get("/thumbnails")
async def list_thumbnails():
    """Las historias que ya tienen miniatura (para el chip de la lista)."""
    repo = SQLThumbnailRepository()
    return {"story_ids": sorted(await repo.story_ids())}
