"""Spec-830: el video de la Calabaza por la API, como lo hace Lucas: voz → tomas → elegir →
otra toma → armar → descargar; con audiogen, ComfyUI y la biblioteca de mentira (sin GPU)."""

import asyncio
import importlib
import io
import uuid
import zipfile
from collections.abc import AsyncIterator

import httpx
import pytest

from src.application.services.calabaza import config as cal_config
from src.application.services.calabaza import servicio
from src.application.services.calabaza.audio import duracion
from src.config import settings
from src.domain.models import GeneratedNarrative
from src.infrastructure.adapters import MockLLMAdapter
from src.infrastructure.database.connection import init_db
from src.infrastructure.database.repositories import SQLGeneratedNarrativeRepository
from src.infrastructure.factories import LLMFactory
from src.main import app
from src.presentation import calabaza_jobs
from tests.support.fake_calabaza import FakeAudiogen, biblioteca
from tests.support.fake_comfy import FakeComfy

_PAYLOAD = {
    "title": "El monte prohibido",
    "protagonista": "Ernesto: camionero",
    "relator": "Primera persona en pasado. Narrador: Ernesto.",
    "escenarios": "El monte: un monte de espinos",
    "sinopsis": "Una familia se pierde en el monte.",
}
CONTENT = "\n\n".join(f"## Acto {a}\n\nPárrafo del acto {a}." for a in range(1, 6))
INTRO = (
    "Bienvenidos a la cripta. Esta noche visitamos una casa de campo, escuchamos viejas "
    "advertencias y miramos de lejos un monte que nadie cruza después de la siesta. "
    "Les presento El monte prohibido."
)
OUTRO = "La familia salió del monte. Pero algo vino con ellos. Buenas noches."


@pytest.fixture
async def ctx(monkeypatch, tmp_path) -> AsyncIterator[dict]:
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{tmp_path / 'cal.db'}")
    monkeypatch.setattr(settings, "calabaza_dir", str(tmp_path / "calabaza"))
    monkeypatch.setattr(settings, "banco_dir", str(biblioteca(tmp_path / "banco")))
    monkeypatch.setattr(
        LLMFactory, "get_provider", staticmethod(lambda *_a, **_k: MockLLMAdapter())
    )
    # El armado chico, para que el test no renderice 1080p.
    cfg = cal_config.config().model_copy(deep=True)
    cfg.armado.ancho, cfg.armado.alto = 320, 180
    for modulo in (servicio, importlib.import_module("src.presentation.routers.calabaza_router")):
        monkeypatch.setattr(modulo, "config", lambda: cfg)
    comfy, voz = FakeComfy(), FakeAudiogen()
    monkeypatch.setattr(calabaza_jobs, "comfy_client", lambda: comfy)
    monkeypatch.setattr(calabaza_jobs, "audiogen_client", lambda: voz)
    await init_db()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        story = (await c.post("/api/v1/stories?action=save", json=_PAYLOAD)).json()["id"]
        narrative = await SQLGeneratedNarrativeRepository().save(
            GeneratedNarrative(
                story_template_id=uuid.UUID(story), title="El monte prohibido", content=CONTENT
            )
        )
        nid = str(narrative.id)
        job = (
            await c.post(
                f"/api/v1/stories/{story}/jobs", json={"kind": "video_script", "narrative_id": nid}
            )
        ).json()
        assert (await _esperar(c, job["job_id"]))["status"] == "done"
        r = await c.put(
            f"/api/v1/generated-narratives/{nid}/video-script/presenter",
            json={"intro": INTRO, "outro": OUTRO},
        )
        assert r.status_code == 200, r.text
        yield {"c": c, "story": story, "nid": nid, "comfy": comfy, "voz": voz, "cfg": cfg}


def _tomas(ctx) -> int:
    return sum(1 for x in ctx["comfy"].llamadas if x.startswith("ltx"))


async def _esperar(c, job_id: str) -> dict:
    for _ in range(2400):
        job = (await c.get(f"/api/v1/jobs/{job_id}")).json()
        if job["status"] in ("done", "failed"):
            return job
        await asyncio.sleep(0.05)
    raise AssertionError("el job no terminó")


async def _paso(ctx, paso: str, cual: str = "intro", tramo: int | None = None) -> dict:
    c = ctx["c"]
    r = await c.post(
        f"/api/v1/stories/{ctx['story']}/jobs",
        json={
            "kind": "calabaza_video",
            "narrative_id": ctx["nid"],
            "cual": cual,
            "paso": paso,
            "tramo": tramo,
        },
    )
    assert r.status_code == 202, r.text
    assert r.json()["params"]["estimated_seconds"] > 0
    return await _esperar(c, r.json()["job_id"])


async def _vista(ctx, cual: str = "intro") -> dict:
    return (await ctx["c"].get(f"/api/v1/generated-narratives/{ctx['nid']}/calabaza")).json()[cual]


async def _elegir(ctx, n: int, semilla: int, cual: str = "intro") -> httpx.Response:
    return await ctx["c"].put(
        f"/api/v1/generated-narratives/{ctx['nid']}/calabaza/{cual}/tramos/{n}/elegida",
        json={"semilla": semilla},
    )


async def test_lucas_de_punta_a_punta(ctx):
    v = await _vista(ctx)
    assert v["hay_texto"] and not v["hay_voz"] and v["tramos"] == []

    # 1. La voz y el plan, sin GPU.
    assert (await _paso(ctx, "voz"))["status"] == "done"
    v = await _vista(ctx)
    assert v["texto_al_dia"] and v["voz_segundos"] > 0
    assert len(ctx["voz"].pedidos) == 3  # una oración por pedido
    assert v["tramos"] and all(not t["tomas"] for t in v["tramos"])
    assert v["tramos"][0]["plano"] == "medio"
    assert v["faltan_tomas"] == len(v["tramos"])
    assert _tomas(ctx) == 0

    # 2. Las tomas: la semilla 11 se acerca y se descarta sola; quedan dos que sirven por tramo.
    ctx["comfy"].se_acercan = {11}
    assert (await _paso(ctx, "tomas"))["status"] == "done"
    v = await _vista(ctx)
    assert v["faltan_tomas"] == 0 and v["tramos_sin_tomas"] == 0
    for t in v["tramos"]:
        assert [x["semilla"] for x in t["tomas"]] == [23, 37]
        assert all(x["sirve"] for x in t["tomas"])
    r = await ctx["c"].get(v["tramos"][0]["tomas"][0]["url"].removeprefix("http://test"))
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"
    assert v["faltan_elegir"] == len(v["tramos"])

    # 3. Armar sin elegir todo: el job lo dice (no arma).
    job = await _paso(ctx, "armar")
    assert job["status"] == "failed" and "Falta elegir" in job["error"]

    # 4. Elige una por tramo y arma.
    for t in v["tramos"]:
        assert (await _elegir(ctx, t["n"], 37 if t["n"] == 1 else 23)).status_code == 200
    assert (await _elegir(ctx, 1, 999)).status_code == 404
    assert (await _paso(ctx, "armar"))["status"] == "done"
    v = await _vista(ctx)
    assert v["faltan_elegir"] == 0 and v["armado"]["al_dia"]
    z = await ctx["c"].get(v["armado"]["zip"])
    assert z.status_code == 200
    archivos = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    fcpxml = next(a for a in archivos if a.endswith(".fcpxml"))
    xml = zipfile.ZipFile(io.BytesIO(z.content)).read(fcpxml).decode()
    assert "toma_01_" in xml and "_s37" in xml and 'enabled="0"' in xml and "voz_calabaza" in xml
    assert any(a.endswith("LEEME.txt") for a in archivos) and any(
        a.endswith("titulo_alfa.mov") for a in archivos
    )
    mp4 = await ctx["c"].get(v["armado"]["mp4"])
    assert mp4.status_code == 200

    # 5. «Otra toma» suma (no reemplaza); el armado sigue al día hasta que elija otra.
    antes = _tomas(ctx)
    assert (await _paso(ctx, "toma", tramo=2))["status"] == "done"
    v = await _vista(ctx)
    assert len(v["tramos"][1]["tomas"]) == 3 and _tomas(ctx) == antes + 1
    assert v["tramos"][1]["elegida"] == 23 and v["armado"]["al_dia"]
    nueva = v["tramos"][1]["tomas"][-1]["semilla"]
    await _elegir(ctx, 2, nueva)
    assert not (await _vista(ctx))["armado"]["al_dia"]


async def test_cambiar_una_oracion_rehace_solo_lo_suyo(ctx):
    await _paso(ctx, "tomas")
    v = await _vista(ctx)
    llamadas, pedidos = _tomas(ctx), len(ctx["voz"].pedidos)
    tramos_antes = {t["texto"]: t for t in v["tramos"]}
    nuevo = INTRO.replace("Les presento El monte prohibido.", "Con ustedes: El monte prohibido.")
    await ctx["c"].put(
        f"/api/v1/generated-narratives/{ctx['nid']}/video-script/presenter", json={"intro": nuevo}
    )
    v = await _vista(ctx)
    assert not v["texto_al_dia"] and v["tramos"] == []
    job = await _paso(ctx, "toma", tramo=1)
    assert job["status"] == "failed" and "Cambiaste" in job["error"]
    assert (await _paso(ctx, "tomas"))["status"] == "done"
    assert ctx["voz"].pedidos[pedidos:] == ["Con ustedes: El monte prohibido."]
    v = await _vista(ctx)
    reusados = [t for t in v["tramos"] if t["texto"] in tramos_antes]
    assert reusados and all(t["tomas"] == tramos_antes[t["texto"]]["tomas"] for t in reusados)
    nuevos = len(v["tramos"]) - len(reusados)
    assert _tomas(ctx) - llamadas == 2 * nuevos


async def test_ningun_tramo_queda_vacio(ctx):
    ctx["comfy"].se_acercan = set(ctx["cfg"].tomas.semillas)
    assert (await _paso(ctx, "tomas", cual="outro"))["status"] == "done"
    v = await _vista(ctx, "outro")
    assert v["tramos_sin_tomas"] == 0 and v["faltan_tomas"] == 0
    for t in v["tramos"]:
        assert len(t["tomas"]) == 2 and not any(x["sirve"] for x in t["tomas"])
    # «Otra toma» con todo acercándose: muestra la mejor igual (nunca se queda sin nada).
    assert (await _paso(ctx, "toma", cual="outro", tramo=1))["status"] == "done"
    assert len((await _vista(ctx, "outro"))["tramos"][0]["tomas"]) == 3


async def test_errores_para_lucas(ctx):
    c = ctx["c"]
    url = f"/api/v1/stories/{ctx['story']}/jobs"
    base = {"kind": "calabaza_video", "narrative_id": ctx["nid"]}
    assert (await c.post(url, json={**base, "cual": "medio", "paso": "voz"})).status_code == 422
    assert (await c.post(url, json={**base, "cual": "intro", "paso": "bailar"})).status_code == 422
    assert (await c.post(url, json={**base, "cual": "intro", "paso": "toma"})).status_code == 422
    ctx["voz"].caida = True
    job = await _paso(ctx, "voz")
    assert job["status"] == "failed" and "Avisale a tu papá" in job["error"]
    r = await c.get(
        f"/api/v1/generated-narratives/{ctx['nid']}/calabaza/intro/archivos/../../cal.db"
    )
    assert r.status_code == 404


async def test_el_mp4_dura_lo_que_la_linea_de_tiempo(ctx, tmp_path):
    await _paso(ctx, "tomas", cual="outro")
    v = await _vista(ctx, "outro")
    for t in v["tramos"]:
        await _elegir(ctx, t["n"], t["tomas"][0]["semilla"], cual="outro")
    assert (await _paso(ctx, "armar", cual="outro"))["status"] == "done"
    v = await _vista(ctx, "outro")
    mp4 = tmp_path / "o.mp4"
    mp4.write_bytes((await ctx["c"].get(v["armado"]["mp4"])).content)
    assert abs(duracion(mp4) - v["armado"]["segundos"]) < 0.2
    assert v["armado"]["segundos"] > v["voz_segundos"]  # + los ojos que se apagan
