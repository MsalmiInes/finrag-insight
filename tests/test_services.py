"""Services : persistance, sondes de santé, cycle de vie du moteur et de l'application."""

import asyncio
from typing import Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.schemas.chat import ChunkCitation, utcnow
from app.services import health, rag_service
from app.services.chat_store import list_history, save_exchange


# ---------- chat_store ----------
async def test_save_exchange_creates_session_and_two_messages(db_factory: async_sessionmaker[AsyncSession]) -> None:
    cite = ChunkCitation(chunk_id="c1", document_id="a.pdf", score=0.5, content_snippet="x")
    await save_exchange(
        session_id="s1",
        prompt="Q ?",
        answer="R",
        citations=[cite],
        latency_ms=12.5,
        started_at=utcnow(),
        factory=db_factory,
    )
    await save_exchange(
        session_id="s1",
        prompt="Q2 ?",
        answer="R2",
        citations=[],
        latency_ms=None,
        started_at=utcnow(),
        factory=db_factory,
    )
    async with db_factory() as session:
        total, rows = await list_history(session, limit=10, offset=0)
        assert total == 4
        assert {r.role for r in rows} == {"user", "assistant"}
        cited = [r for r in rows if r.citations_data]
        assert (cited[0].citations_data or [{}])[0]["chunk_id"] == "c1"


async def test_list_history_filters_by_session(db_factory: async_sessionmaker[AsyncSession]) -> None:
    for sid in ("a", "b"):
        await save_exchange(
            session_id=sid,
            prompt="q ?",
            answer="r",
            citations=[],
            latency_ms=1.0,
            started_at=utcnow(),
            factory=db_factory,
        )
    async with db_factory() as session:
        total, rows = await list_history(session, 10, 0, session_id="a")
    assert total == 2 and {r.session_id for r in rows} == {"a"}


# ---------- health ----------
async def test_check_postgres_true_and_false(
    monkeypatch: pytest.MonkeyPatch, db_factory: async_sessionmaker[AsyncSession]
) -> None:
    engine = db_factory.kw["bind"]
    monkeypatch.setattr(health, "engine", engine)
    assert await health.check_postgres() is True

    class Broken:
        def connect(self) -> Any:
            raise ConnectionRefusedError

    monkeypatch.setattr(health, "engine", Broken())
    assert await health.check_postgres() is False


async def test_check_qdrant_true_and_false(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "_qdrant_probe", lambda: True)
    assert await health.check_qdrant() is True

    def down() -> bool:
        raise ConnectionError

    monkeypatch.setattr(health, "_qdrant_probe", down)
    assert await health.check_qdrant() is False


def test_qdrant_probe_uses_client(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = MagicMock()
    monkeypatch.setattr("qdrant_client.QdrantClient", lambda **kwargs: fake)
    assert health._qdrant_probe() is True
    fake.get_collections.assert_called_once()


# ---------- rag_service ----------
@pytest.fixture()
def clean_service(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rag_service, "_engine", None)
    monkeypatch.setattr(rag_service, "_lock", None)


async def test_get_engine_builds_once(monkeypatch: pytest.MonkeyPatch, clean_service: None) -> None:
    built = MagicMock(docs=[1, 2, 3])
    factory = MagicMock(return_value=built)
    monkeypatch.setattr(rag_service, "_build_engine", factory)
    assert rag_service.engine_ready() is False
    first, second = await asyncio.gather(rag_service.get_engine(), rag_service.get_engine())
    assert first is second is built and factory.call_count == 1 and rag_service.engine_ready() is True
    assert await rag_service.get_engine() is built


def test_build_engine_warms_up(monkeypatch: pytest.MonkeyPatch, rag_engine: Any) -> None:
    monkeypatch.setattr("app.services.rag_engine.HybridRAGEngine", lambda: rag_engine)
    assert rag_service._build_engine() is rag_engine


async def test_warm_up_swallows_errors(monkeypatch: pytest.MonkeyPatch, clean_service: None) -> None:
    def boom() -> None:
        raise RuntimeError("Qdrant absent")

    monkeypatch.setattr(rag_service, "_build_engine", boom)
    await rag_service.warm_up()  # ne doit pas lever
    assert rag_service.engine_ready() is False


# ---------- lifespan ----------
async def test_lifespan_starts_and_stops_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import main

    calls: list[str] = []

    async def fake_warm_up() -> None:
        calls.append("warm")

    monkeypatch.delenv("RAG_WARMUP", raising=False)
    monkeypatch.setattr(main.rag_service, "warm_up", fake_warm_up)
    monkeypatch.setattr(
        main,
        "engine",
        MagicMock(begin=MagicMock(side_effect=OSError("pas de base")), dispose=MagicMock(side_effect=_async_noop)),
    )
    async with main.app.router.lifespan_context(main.app):
        await asyncio.sleep(0)
    assert calls == ["warm"]


async def _async_noop() -> None:
    return None


def test_network_is_blocked_during_tests() -> None:
    """Garde-fou : un test qui tenterait un vrai appel réseau (Qdrant, Groq...) doit échouer."""
    import socket

    with pytest.raises(RuntimeError, match="Accès réseau interdit"), socket.socket() as s:
        s.connect(("example.com", 80))
