"""Spec-870 T1.4: `GET /video/historias`, las tarjetas de «Para el video»."""

from collections.abc import AsyncIterator
from datetime import datetime, timedelta

import httpx
import pytest

from src.application.services.video.script_builder import narrative_hash
from src.config import settings
from src.domain.models import GeneratedNarrative, Story
from src.domain.video import PresenterLines, ReadingBlock, VideoScript
from src.infrastructure.database.connection import init_db
from src.infrastructure.database.repositories import (
    SQLGeneratedNarrativeRepository,
    SQLStoryRepository,
    SQLVideoScriptRepository,
)
from src.main import app

UNO = "## Acto 1\n\nUno.\n\nDos."
T0 = datetime(2026, 12, 1, 10, 0)


@pytest.fixture
async def client(monkeypatch, tmp_path) -> AsyncIterator[httpx.AsyncClient]:
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{tmp_path / 'h.db'}")
    await init_db()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _historia(title: str, structure: str = "medio") -> Story:
    story = Story(
        title=title,
        protagonista="Ernesto",
        relator="Primera persona",
        sinopsis="…",
        structure=structure,
    )
    await SQLStoryRepository().save(story)
    return story


async def _version(story: Story, horas: int, content: str = UNO) -> GeneratedNarrative:
    return await SQLGeneratedNarrativeRepository().save(
        GeneratedNarrative(
            story_template_id=story.id,
            title="v",
            content=content,
            created_at=T0 + timedelta(hours=horas),
        )
    )


async def _guion(narrative: GeneratedNarrative, parrafos: int = 2, content: str = UNO) -> None:
    await SQLVideoScriptRepository().save(
        VideoScript(
            narrative_id=narrative.id,
            narra="hombre",
            lector="Lucas",
            bloques=[
                ReadingBlock(acto=1, desde=1, hasta=1, indicacion="Tranquilo.", pausa="corta")
            ],
            momentos=[],
            calabaza=PresenterLines(intro="Bienvenidos.", outro="… Buenas noches."),
            parrafos_por_acto={1: parrafos},
            narrative_hash=narrative_hash(content),
            seed=1,
        )
    )


async def test_sin_relatos_la_lista_esta_vacia(client):
    await _historia("Sin relato")
    resp = await client.get("/api/v1/video/historias")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_las_tarjetas(client, monkeypatch):
    await _historia("Sin relato")

    sin_guion = await _historia("Sin guion")
    await _version(sin_guion, 1)

    al_dia = await _historia("Al día")
    await _guion(await _version(al_dia, 2))

    viejo = await _historia("Párrafos cambiados")
    await _guion(await _version(viejo, 3, content="## Acto 1\n\nUno."), parrafos=2, content=UNO)

    nueva = await _historia("Versión nueva")
    con = await _version(nueva, 4)
    await _guion(con)
    otra = await _version(nueva, 5)

    apagado = await _historia("Corto apagado", structure="corto")
    await _version(apagado, 0)
    monkeypatch.setattr(type(settings), "structure_enabled", lambda _self, s: s != "corto")

    tarjetas = (await client.get("/api/v1/video/historias")).json()
    por = {t["title"]: t for t in tarjetas}

    assert [t["title"] for t in tarjetas] == [
        "Versión nueva",
        "Párrafos cambiados",
        "Al día",
        "Sin guion",
        "Corto apagado",
    ]
    assert "Sin relato" not in por
    assert (por["Sin guion"]["con_guion"], por["Sin guion"]["estado"]) == (False, None)
    assert (por["Al día"]["con_guion"], por["Al día"]["estado"]) == (True, "al_dia")
    assert por["Párrafos cambiados"]["estado"] == "cambiaron_parrafos"
    assert por["Versión nueva"]["narrative_id"] == str(con.id)
    assert por["Versión nueva"]["nueva_sin_guion_id"] == str(otra.id)
    assert por["Al día"]["nueva_sin_guion_id"] is None
    assert por["Corto apagado"]["ia_disponible"] is False
    assert por["Corto apagado"]["ia_nota"]
    assert por["Corto apagado"]["structure"] == "corto"
    assert por["Al día"]["ia_disponible"] is True
    assert por["Al día"]["trabajando"] is False
    # Spec-900: en qué andan el intro y el outro; sin guion, todavía no hay piezas.
    sin_empezar = {"clave": "sin_empezar", "paso": 1, "faltan": 0}
    assert (por["Al día"]["intro"], por["Al día"]["outro"]) == (sin_empezar, sin_empezar)
    assert (por["Sin guion"]["intro"], por["Sin guion"]["outro"]) == (None, None)
    assert por["Al día"]["trabajo"] is None


async def test_con_la_ia_trabajando(client):
    from src.domain.jobs import Job, JobKind
    from src.infrastructure.database.repositories import SQLJobRepository

    story = await _historia("Ocupada")
    await _version(story, 1)
    await SQLJobRepository().create(Job(story_id=story.id, kind=JobKind.FULL_GENERATION))

    [tarjeta] = (await client.get("/api/v1/video/historias")).json()
    assert tarjeta["trabajando"] is True
    assert tarjeta["trabajo"] == {"kind": "full_generation", "cual": None, "paso": None}


async def test_dice_que_se_esta_haciendo_de_la_calabaza(client):
    from src.domain.jobs import Job, JobKind
    from src.infrastructure.database.repositories import SQLJobRepository

    story = await _historia("Con tomas")
    await _guion(await _version(story, 1))
    await SQLJobRepository().create(
        Job(
            story_id=story.id,
            kind=JobKind.CALABAZA_VIDEO,
            params={"cual": "intro", "paso": "tomas"},
        )
    )

    [tarjeta] = (await client.get("/api/v1/video/historias")).json()
    assert tarjeta["trabajo"] == {"kind": "calabaza_video", "cual": "intro", "paso": "tomas"}
