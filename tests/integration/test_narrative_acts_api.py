"""Spec-610 T1.2: PUT /generated-narratives/{id}/acts/{n} (corregir el relato en la web)."""

import asyncio
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest

from src.application.services import narrative_acts
from src.config import settings
from src.domain.jobs import Job, JobKind
from src.domain.models import GeneratedNarrative
from src.infrastructure.database.connection import init_db
from src.infrastructure.database.repositories import (
    SQLGeneratedNarrativeRepository,
    SQLJobRepository,
)
from src.main import app

_PAYLOAD = {
    "title": "No te detengas en el bosque",
    "protagonista": "Ernesto: camionero",
    "relator": "Primera persona en pasado. Narrador: Ernesto.",
    "escenarios": "El bosque: la ruta",
    "sinopsis": "Un camión se queda en el bosque.",
}
_CONTENT = (
    "## Acto 1\n\nNunca se lo conté a nadie.\n\nEsa noche venía manejando.\n\n"
    "## Acto 2\n\nBajé a mirar el motor y había un silencio sepulcral."
)


@pytest.fixture
async def client(monkeypatch, tmp_path) -> AsyncIterator[httpx.AsyncClient]:
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{tmp_path / 'acts.db'}")
    await init_db()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _narrative(client: httpx.AsyncClient) -> GeneratedNarrative:
    resp = await client.post("/api/v1/stories?action=save", json=_PAYLOAD)
    assert resp.status_code in (200, 201), resp.text
    narrative = GeneratedNarrative(
        story_template_id=uuid.UUID(resp.json()["id"]), title="v1", content=_CONTENT
    )
    return await SQLGeneratedNarrativeRepository().save(narrative)


def _url(narrative_id, number) -> str:
    return f"/api/v1/generated-narratives/{narrative_id}/acts/{number}"


async def _base(narrative_id, number) -> str:
    """Lo guardado de un acto: lo que la página manda como `base` (Spec-930)."""
    saved = await SQLGeneratedNarrativeRepository().get_by_id(narrative_id)
    return narrative_acts.split(saved.content).acts[number]


async def test_corrige_un_acto_y_no_toca_los_demas(client):
    narrative = await _narrative(client)

    resp = await client.put(
        _url(narrative.id, 2),
        json={
            "text": "Bajé a mirar el motor.\r\n\r\n\r\nNo vi nada.  ",
            "base": await _base(narrative.id, 2),
        },
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "number": 2,
        "text": "Bajé a mirar el motor.\n\nNo vi nada.",
        "paragraphs": 2,
        "words": 8,
    }
    saved = await SQLGeneratedNarrativeRepository().get_by_id(narrative.id)
    assert saved.content == (
        "## Acto 1\n\nNunca se lo conté a nadie.\n\nEsa noche venía manejando.\n\n"
        "## Acto 2\n\nBajé a mirar el motor.\n\nNo vi nada."
    )
    assert (saved.title, saved.created_at) == (narrative.title, narrative.created_at)


async def test_el_control_de_repeticion_mira_lo_corregido(client):
    narrative = await _narrative(client)
    antes = await client.get(f"/api/v1/generated-narratives/{narrative.id}/repetition")
    assert antes.json()["acts"][1]["cliches"]

    await client.put(
        _url(narrative.id, 2),
        json={"text": "Bajé a mirar el motor.", "base": await _base(narrative.id, 2)},
    )

    despues = await client.get(f"/api/v1/generated-narratives/{narrative.id}/repetition")
    assert despues.json()["acts"][1]["cliches"] == []


async def test_acto_vacio(client):
    narrative = await _narrative(client)
    resp = await client.put(_url(narrative.id, 1), json={"text": " \n\n  "})
    assert resp.status_code == 422
    assert "vacío" in resp.json()["detail"]


async def test_acto_que_no_existe(client):
    narrative = await _narrative(client)
    resp = await client.put(_url(narrative.id, 4), json={"text": "Algo."})
    assert resp.status_code == 404
    assert "acto 4" in resp.json()["detail"]


async def test_relato_que_no_existe(client):
    resp = await client.put(_url(uuid.uuid4(), 1), json={"text": "Algo."})
    assert resp.status_code == 404


async def test_id_invalido(client):
    resp = await client.put(_url("no-es-uuid", 1), json={"text": "Algo."})
    assert resp.status_code == 400


async def test_con_la_ia_trabajando_en_la_historia(client):
    narrative = await _narrative(client)
    job = await SQLJobRepository().create(
        Job(story_id=narrative.story_template_id, kind=JobKind.REGENERATE_VOZ)
    )

    resp = await client.put(_url(narrative.id, 1), json={"text": "Algo.", "base": "x"})

    assert resp.status_code == 409
    assert resp.headers["x-job-id"] == str(job.id)
    saved = await SQLGeneratedNarrativeRepository().get_by_id(narrative.id)
    assert saved.content == _CONTENT


async def test_la_web_lee_el_ritmo_de_lectura(client):
    resp = await client.get("/api/v1/video/lectura")
    assert resp.status_code == 200
    assert resp.json() == {
        "palabras_por_minuto": 150,
        "episodio_minutos": {"desde": 12, "hasta": 17},
        "estructura": "medio",
    }


async def test_el_episodio_del_relato_corto_dura_menos(client):
    """Spec-650: con los actos del relato, el episodio es el de su largo."""
    corto = (await client.get("/api/v1/video/lectura?actos=3")).json()
    assert corto["episodio_minutos"] == {"desde": 6, "hasta": 8}
    assert corto["estructura"] == "corto"
    largo = (await client.get("/api/v1/video/lectura?actos=5")).json()
    assert largo["episodio_minutos"] == {"desde": 12, "hasta": 17}
    raro = (await client.get("/api/v1/video/lectura?actos=4")).json()
    assert raro["estructura"] == "medio"


async def test_no_pisa_un_acto_que_no_es_el_que_la_pagina_tenia(client):
    """Spec-930: dos relatos quedaron con el texto de otro. Si `base` no es lo guardado, no."""
    narrative = await _narrative(client)
    antes = (await SQLGeneratedNarrativeRepository().get_by_id(narrative.id)).content

    de_otro = await client.put(
        _url(narrative.id, 1), json={"text": "De otro relato.", "base": "El otro relato."}
    )
    sin_base = await client.put(_url(narrative.id, 1), json={"text": "Página vieja."})

    assert (de_otro.status_code, sin_base.status_code) == (412, 422)
    assert "recargá" in de_otro.json()["detail"] and "recargá" in sin_base.json()["detail"]
    assert (await SQLGeneratedNarrativeRepository().get_by_id(narrative.id)).content == antes


async def test_dos_actos_guardados_a_la_vez_quedan_los_dos(client):
    narrative = await _narrative(client)
    pedidos = [
        client.put(
            _url(narrative.id, n),
            json={"text": f"Nuevo {n}.", "base": await _base(narrative.id, n)},
        )
        for n in (1, 2)
    ]
    assert [r.status_code for r in await asyncio.gather(*pedidos)] == [200, 200]
    assert [await _base(narrative.id, n) for n in (1, 2)] == ["Nuevo 1.", "Nuevo 2."]
