"""Tests d'intégration de l'API (httpx.AsyncClient + ASGITransport). Moteur, LLM et base sont des doublures."""

import json
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import routes_system
from app.schemas.chat import utcnow
from app.services import rag_engine as engine_module
from app.services.chat_store import save_exchange
from tests.conftest import FakeEngine


def sse_events(response: httpx.Response) -> list[dict[str, Any]]:
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


# ---------- /health ----------
async def test_health_healthy(async_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def up() -> bool:
        return True

    monkeypatch.setattr(routes_system, "check_postgres", up)
    monkeypatch.setattr(routes_system, "check_qdrant", up)
    monkeypatch.setattr(routes_system, "engine_ready", lambda: True)
    r = await async_client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy" and all(r.json()["services"].values())


async def test_health_degraded_when_dependencies_down(
    async_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def down() -> bool:
        return False

    monkeypatch.setattr(routes_system, "check_postgres", down)
    monkeypatch.setattr(routes_system, "check_qdrant", down)
    r = await async_client.get("/health")
    body = r.json()
    assert r.status_code == 200 and body["status"] == "degraded"
    assert body["services"]["postgresql"] is False and body["services"]["qdrant"] is False


# ---------- /api/v1/chat/stream (SSE) ----------
async def test_stream_is_server_sent_events(async_client: httpx.AsyncClient) -> None:
    r = await async_client.post(
        "/api/v1/chat/stream",
        json={"prompt": "CA d'Orange en 2024 ?", "session_id": "t-1", "filters": {"societe": "orange"}},
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = sse_events(r)
    types_seen = [e["type"] for e in events]
    assert types_seen[0] == "status" and types_seen[-1] == "done"
    assert types_seen.index("sources") < types_seen.index("token") < types_seen.index("done")
    assert "error" not in types_seen


async def test_stream_packets_content(async_client: httpx.AsyncClient, fake_engine: FakeEngine) -> None:
    r = await async_client.post(
        "/api/v1/chat/stream", json={"prompt": "CA d'Orange en 2024 ?", "top_k": 3, "filters": {"societe": "Orange"}}
    )
    events = sse_events(r)
    sources = next(e for e in events if e["type"] == "sources")
    assert sources["citations"][0]["metadata"]["page"] == 105
    assert sources["citations"][0]["document_id"] == "orange_2024.pdf"
    text = "".join(e["content"] for e in events if e["type"] == "token")
    assert text == "40 260 M€ (orange_2024.pdf, p. 105)"
    done = events[-1]
    assert done["total_latency_ms"] >= 0 and {"rerank", "ttft", "generation"} <= set(done["timings_ms"])
    assert fake_engine.calls == [("CA d'Orange en 2024 ?", {"societe": "orange"}, 3)]  # filtre normalisé


async def test_stream_without_chunks_returns_no_answer(
    async_client: httpx.AsyncClient, fake_engine: FakeEngine
) -> None:
    fake_engine.final = []
    events = sse_events(await async_client.post("/api/v1/chat/stream", json={"prompt": "question sans réponse"}))
    token = next(e for e in events if e["type"] == "token")
    assert token["content"].startswith("Je ne trouve pas")


async def test_stream_llm_failure_becomes_error_event(
    async_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(question: str, chunks: list[dict]) -> Any:
        raise RuntimeError("LLM_API_KEY manquante")
        yield  # pragma: no cover

    monkeypatch.setattr(engine_module, "stream_llm", broken)
    r = await async_client.post("/api/v1/chat/stream", json={"prompt": "question valide"})
    events = sse_events(r)
    assert r.status_code == 200 and events[-1]["type"] == "error"
    assert "LLM non configuré" in events[-1]["message"]
    assert "Traceback" not in r.text and "LLM_API_KEY manquante" not in r.text


async def test_stream_persists_exchange_in_database(async_client: httpx.AsyncClient) -> None:
    await async_client.post("/api/v1/chat/stream", json={"prompt": "CA d'Orange en 2024 ?", "session_id": "persist-1"})
    r = await async_client.get("/api/v1/history", params={"session_id": "persist-1"})
    body = r.json()
    assert body["total"] == 2
    assert {m["role"] for m in body["items"]} == {"user", "assistant"}
    assistant = next(m for m in body["items"] if m["role"] == "assistant")
    assert assistant["content"].startswith("40 260") and assistant["citations"][0]["chunk_id"] == "orange_p105_c1"


# ---------- /api/v1/chat/sync ----------
async def test_sync_endpoint(async_client: httpx.AsyncClient) -> None:
    r = await async_client.post("/api/v1/chat/sync", json={"prompt": "CA d'Orange en 2024 ?"})
    body = r.json()
    assert r.status_code == 200 and body["response"].startswith("40 260")
    assert body["citations"][0]["document_id"] == "orange_2024.pdf"


async def test_sync_returns_503_on_pipeline_error(
    async_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(question: str, chunks: list[dict]) -> Any:
        raise OSError("réseau coupé")
        yield  # pragma: no cover

    monkeypatch.setattr(engine_module, "stream_llm", broken)
    r = await async_client.post("/api/v1/chat/sync", json={"prompt": "question valide"})
    assert r.status_code == 503


# ---------- validation : 422 normalisé ----------
@pytest.mark.parametrize(
    "payload",
    [
        {"prompt": ""},
        {"prompt": "ab"},
        {},
        {"prompt": "ok ok", "top_k": 0},
        {"prompt": "ok ok", "top_k": 21},
        {"prompt": "ok ok", "filters": {"page": "1"}},
        {"prompt": "ok ok", "extra": 1},
    ],
)
async def test_invalid_payload_returns_normalized_422(async_client: httpx.AsyncClient, payload: dict) -> None:
    r = await async_client.post("/api/v1/chat/stream", json=payload)
    assert r.status_code == 422
    body = r.json()
    assert body["error"] == "validation_error" and isinstance(body["detail"], list)
    assert "Traceback" not in r.text


async def test_unknown_route_is_normalized(async_client: httpx.AsyncClient) -> None:
    r = await async_client.get("/nope")
    assert r.status_code == 404 and r.json()["error"] == "http_error"


async def test_unhandled_exception_returns_clean_500(
    async_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.main import app

    async def boom() -> None:
        raise ValueError("secret interne")

    app.add_api_route("/_boom", boom)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/_boom")
    assert r.status_code == 500 and "secret interne" not in r.text


async def test_swagger_lists_the_contract(async_client: httpx.AsyncClient) -> None:
    paths = (await async_client.get("/openapi.json")).json()["paths"]
    assert {"/health", "/api/v1/chat/sync", "/api/v1/chat/stream", "/api/v1/history"} <= set(paths)


# ---------- /api/v1/history ----------
async def test_history_pagination_and_order(
    async_client: httpx.AsyncClient, db_factory: async_sessionmaker[AsyncSession]
) -> None:
    for i in range(3):
        await save_exchange(
            session_id="h-1",
            prompt=f"question {i}",
            answer=f"réponse {i}",
            citations=[],
            latency_ms=10.0,
            started_at=utcnow(),
            factory=db_factory,
        )
    body = (await async_client.get("/api/v1/history", params={"limit": 2})).json()
    assert body["total"] == 6 and len(body["items"]) == 2 and body["limit"] == 2
    page2 = (await async_client.get("/api/v1/history", params={"limit": 2, "offset": 2})).json()
    assert len(page2["items"]) == 2 and page2["offset"] == 2


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
async def test_history_rejects_bad_pagination(async_client: httpx.AsyncClient, params: dict) -> None:
    assert (await async_client.get("/api/v1/history", params=params)).status_code == 422


async def test_history_503_when_database_down(async_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy.exc import SQLAlchemyError

    async def broken(*args: Any, **kwargs: Any) -> Any:
        raise SQLAlchemyError("down")

    monkeypatch.setattr(routes_system, "list_history", broken)
    assert (await async_client.get("/api/v1/history")).status_code == 503
