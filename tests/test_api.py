"""Tests de l'API HTTP (FastAPI TestClient). Moteur, LLM et base sont remplacés par des doublures."""
import json
import os

import pytest

os.environ["RAG_WARMUP"] = "0"  # ne pas charger les vrais modèles pendant les tests
pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("sqlalchemy")
pytest.importorskip("asyncpg")

from fastapi.testclient import TestClient  # noqa: E402

from app.api import routes_chat, routes_system  # noqa: E402
from app.main import app  # noqa: E402
from app.services import rag_engine  # noqa: E402

CHUNK = {"chunk_id": "orange_p105_c1", "source": "orange_2024.pdf", "page": 105, "societe": "orange",
         "content_type": "text", "content": "Le chiffre d'affaires s'établit à 40 260 millions d'euros.",
         "score_cross": 0.9}


class FakeEngine:
    def search(self, query, filters=None, candidates=20, top_k=5):
        return {"final": [CHUNK], "timings": {"rerank": 5.0}}


@pytest.fixture()
def client(monkeypatch):
    saved = []

    async def fake_engine():
        return FakeEngine()

    async def fake_save(**kwargs):
        saved.append(kwargs)

    monkeypatch.setattr(routes_chat, "get_engine", fake_engine)
    monkeypatch.setattr(routes_chat, "save_exchange", fake_save)
    monkeypatch.setattr(rag_engine, "stream_llm", lambda q, c: iter(["40 260 ", "M€ (orange_2024.pdf, p. 105)"]))
    with TestClient(app) as test_client:
        test_client.saved = saved
        yield test_client


def sse_events(response):
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


def test_stream_format_and_persistence(client):
    r = client.post("/api/v1/chat/stream", json={"prompt": "CA d'Orange en 2024 ?", "session_id": "t-1",
                                                 "filters": {"societe": "orange"}})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = sse_events(r)
    assert [e["type"] for e in events][0] == "status" and events[-1]["type"] == "done"
    assert events[1]["type"] == "sources" and events[1]["citations"][0]["metadata"]["page"] == 105
    assert "".join(e["content"] for e in events if e["type"] == "token").startswith("40 260")
    assert len(client.saved) == 1 and client.saved[0]["session_id"] == "t-1"


def test_sync_endpoint(client):
    r = client.post("/api/v1/chat/sync", json={"prompt": "CA d'Orange en 2024 ?"})
    body = r.json()
    assert r.status_code == 200 and body["response"].startswith("40 260") and body["citations"][0]["document_id"]


@pytest.mark.parametrize("payload", [{"prompt": ""}, {"prompt": "ab"}, {}, {"prompt": "ok ok", "top_k": 99},
                                     {"prompt": "ok ok", "filters": {"page": "1"}}])
def test_invalid_payload_returns_normalized_422(client, payload):
    r = client.post("/api/v1/chat/stream", json=payload)
    assert r.status_code == 422
    body = r.json()
    assert body["error"] == "validation_error" and isinstance(body["detail"], list)
    assert "Traceback" not in r.text


def test_health_degraded_when_dependencies_down(client, monkeypatch):
    async def down():
        return False

    monkeypatch.setattr(routes_system, "check_postgres", down)
    monkeypatch.setattr(routes_system, "check_qdrant", down)
    body = client.get("/health").json()
    assert body["status"] == "degraded" and body["services"]["postgresql"] is False


def test_unknown_route_is_normalized(client):
    r = client.get("/nope")
    assert r.status_code == 404 and r.json()["error"] == "http_error"


def test_swagger_lists_the_contract(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/health", "/api/v1/chat/sync", "/api/v1/chat/stream", "/api/v1/history"} <= set(paths)
