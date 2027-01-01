"""Spec-980: «Ideas» por la API, de la ocurrencia a la historia."""

import asyncio
from collections.abc import AsyncIterator

import httpx
import pytest

from src.config import settings
from src.infrastructure.database.connection import init_db
from src.main import app

API = "/api/v1/ideas"


@pytest.fixture
async def client(monkeypatch, tmp_path) -> AsyncIterator[httpx.AsyncClient]:
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{tmp_path / 't.db'}")
    await init_db()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _anotar(c: httpx.AsyncClient, texto: str) -> str:
    r = await c.post(API, json={"texto": texto})
    assert r.status_code == 201
    return r.json()["id"]


async def _columna(c: httpx.AsyncClient, nivel: str) -> list[str]:
    ideas = (await c.get(API)).json()["ideas"]
    return [i["texto"] for i in ideas if i["nivel"] == nivel and not i["story_id"]]


async def test_anotar_entra_primera_en_esta_verde(client):
    await _anotar(client, "Una")
    await _anotar(client, "  Dos  ")
    assert await _columna(client, "verde") == ["Dos", "Una"]
    assert (await client.post(API, json={"texto": "   "})).status_code == 422
    r = await client.post(API, json={"texto": "x" * 2001})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)


async def test_mover_ordena_la_columna(client):
    a, b, d = [await _anotar(client, t) for t in ("A", "B", "D")]
    for idea, pos in ((a, 0), (b, 0), (d, 1)):
        r = await client.put(f"{API}/{idea}/lugar", json={"nivel": "ya", "posicion": pos})
        assert r.status_code == 200
    assert await _columna(client, "ya") == ["B", "D", "A"]
    await client.put(f"{API}/{b}/lugar", json={"nivel": "ya", "posicion": 99})
    assert await _columna(client, "ya") == ["D", "A", "B"]
    r = await client.put(f"{API}/{b}/lugar", json={"nivel": "otro", "posicion": 0})
    assert r.status_code == 422


async def test_darle_forma_guarda_solo_lo_que_llega(client):
    i = await _anotar(client, "Un faro sin farero")
    await client.patch(f"{API}/{i}", json={"respuestas": {"quien": "A la hija"}})
    r = await client.patch(f"{API}/{i}", json={"respuestas": {"raro": "La luz contesta"}})
    assert r.json()["respuestas"] == {"quien": "A la hija", "raro": "La luz contesta"}
    assert r.json()["respondidas"] == 2 and r.json()["texto"] == "Un faro sin farero"
    r = await client.patch(f"{API}/{i}", json={"respuestas": {"quien": " "}})
    assert r.json()["respondidas"] == 1
    for malo in (
        {"texto": " "},
        {"respuestas": {"nada": "x"}},
        {"respuestas": {"raro": "x" * 2001}},
    ):
        assert (await client.patch(f"{API}/{i}", json=malo)).status_code == 422


async def test_empezar_el_relato_crea_un_borrador_y_un_doble_clic_no_crea_dos(client):
    i = await _anotar(client, "Un faro sin farero. Pero la luz anda.")
    assert (await client.post(f"{API}/{i}/historia")).status_code == 422  # falta la sinopsis
    sinopsis = "La hija del farero vuelve a la isla.\n\nLa luz prende sola."
    await client.patch(f"{API}/{i}", json={"sinopsis": sinopsis})
    dos = await asyncio.gather(*(client.post(f"{API}/{i}/historia") for _ in range(2)))
    assert sorted(r.status_code for r in dos) == [201, 409]
    historia = next(r for r in dos if r.status_code == 201).json()["story_id"]
    estado = (await client.get(f"/api/v1/authoring/stories/{historia}")).json()
    assert estado["direction"]["title"] == "Un faro sin farero"
    assert estado["direction"]["premise"] == sinopsis
    assert len((await client.get("/api/v1/stories")).json()) == 1
    assert await _columna(client, "verde") == []


async def test_si_se_elimina_la_historia_la_idea_vuelve(client):
    i = await _anotar(client, "Un faro")
    await client.patch(f"{API}/{i}", json={"sinopsis": "La luz prende sola."})
    historia = (await client.post(f"{API}/{i}/historia")).json()["story_id"]
    assert (await client.delete(f"/api/v1/stories/{historia}")).status_code < 300
    [idea] = (await client.get(API)).json()["ideas"]
    assert idea["story_id"] is None and idea["sinopsis"] == "La luz prende sola."
    assert await _columna(client, "verde") == ["Un faro"]


async def test_enlazar_a_mano_desenlazar_y_borrar_sin_tocar_la_historia(client):
    creada = await client.post(
        "/api/v1/authoring/stories", json={"title": "El faro", "premise": "Ya estaba escrita."}
    )
    historia = creada.json()["story_id"]
    i = await _anotar(client, "Un faro")
    r = await client.put(f"{API}/{i}/historia", json={"story_id": historia})
    assert r.json()["story_title"] == "El faro"
    r = await client.put(f"{API}/{i}/historia", json={"story_id": None})
    assert r.json()["story_id"] is None
    nadie = "00000000-0000-0000-0000-000000000000"
    r = await client.put(f"{API}/{i}/historia", json={"story_id": nadie})
    assert r.status_code == 404
    await client.put(f"{API}/{i}/historia", json={"story_id": historia})
    assert (await client.delete(f"{API}/{i}")).status_code == 204
    assert (await client.delete(f"{API}/{i}")).status_code == 404
    assert len((await client.get("/api/v1/stories")).json()) == 1


async def test_las_pistas_miran_las_historias_y_las_otras_ideas(client):
    creada = await client.post(
        "/api/v1/authoring/stories",
        json={"title": "El sereno", "premise": "Un sepulturero cava una tumba en el cementerio."},
    )
    await _anotar(client, "La sepulturera del cementerio cava su tumba")
    i = await _anotar(client, "Un sepulturero cava tumbas en un cementerio y ve huellas enormes")
    pistas = (await client.get(f"{API}/{i}/pistas")).json()
    assert {p["tipo"] for p in pistas["parecidas"]} == {"historia", "idea"}
    assert pistas["muy_usado"]
    # La propia historia de la idea no es un parecido.
    historia = creada.json()["story_id"]
    await client.put(f"{API}/{i}/historia", json={"story_id": historia})
    pistas = (await client.get(f"{API}/{i}/pistas")).json()
    assert [p["tipo"] for p in pistas["parecidas"]] == ["idea"]
