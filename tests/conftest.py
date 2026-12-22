"""Fixtures partagées. Principe : AUCUN accès réseau, AUCUN modèle chargé, AUCUNE API payante.

- `mock_qdrant_client` / `mock_cross_encoder` / `mock_embedder` : doublures des dépendances lourdes ;
- `rag_engine` : le VRAI HybridRAGEngine, branché sur ces doublures (on teste notre logique, pas Qdrant) ;
- `async_client` : httpx.AsyncClient + ASGITransport, l'API est appelée en mémoire (pas de port ouvert) ;
- `db_factory` : base SQLite en mémoire à la place de PostgreSQL ;
- `_block_network` (autouse) : fait échouer tout test qui tenterait une vraie connexion.
"""

import os
import socket
import types
from collections.abc import AsyncIterator, Iterator
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ["RAG_WARMUP"] = "0"  # ne jamais charger les vrais modèles pendant les tests

from app.api import routes_chat  # noqa: E402
from app.core.database import Base  # noqa: E402
from app.main import app  # noqa: E402
from app.services.chat_store import save_exchange  # noqa: E402
from app.services.rag_engine import HybridRAGEngine  # noqa: E402

CHUNK: dict[str, Any] = {
    "chunk_id": "orange_p105_c1",
    "source": "orange_2024.pdf",
    "page": 105,
    "societe": "orange",
    "content_type": "text",
    "content": "Le chiffre d'affaires s'établit à 40 260 millions d'euros.",
    "score_cross": 0.9,
}


@pytest.fixture(autouse=True)
def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Toute connexion TCP/UDP sortante est interdite (les sockets locaux AF_UNIX d'asyncio restent permis)."""
    real_connect = socket.socket.connect

    def guarded_connect(self: socket.socket, address: Any) -> Any:
        if self.family == socket.AF_UNIX:
            return real_connect(self, address)
        raise RuntimeError(f"Accès réseau interdit pendant les tests : {address!r}")

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(
        socket.socket,
        "connect_ex",
        lambda self, address: (_ for _ in ()).throw(
            RuntimeError(f"Accès réseau interdit pendant les tests : {address!r}")
        ),
    )


def _point(i: int, text: str, societe: str = "lvmh") -> types.SimpleNamespace:
    payload = {
        "chunk_id": f"c{i}",
        "content": text,
        "page": i,
        "source": f"{societe}.pdf",
        "societe": societe,
        "content_type": "text",
    }
    return types.SimpleNamespace(payload=payload, score=1 - i / 100)


CORPUS = [_point(i, "texte général") for i in range(1, 12)] + [_point(12, "9,1 tonnes de cuivre", "orange")]


@pytest.fixture()
def mock_qdrant_client() -> MagicMock:
    """Faux QdrantClient : `scroll` renvoie le corpus par pages de 5, `query_points` les premiers points."""
    client = MagicMock(name="QdrantClient")

    def scroll(collection_name: str, limit: int, offset: int | None, **_: Any) -> tuple[list[Any], int | None]:
        start = offset or 0
        nxt = start + 5
        return CORPUS[start:nxt], (nxt if nxt < len(CORPUS) else None)

    client.scroll.side_effect = scroll
    client.query_points.side_effect = lambda **kw: types.SimpleNamespace(points=CORPUS[: kw["limit"]])
    return client


@pytest.fixture()
def mock_cross_encoder() -> MagicMock:
    """Faux Cross-Encoder : le chunk qui parle de cuivre obtient le meilleur score."""
    model = MagicMock(name="CrossEncoder")
    model.predict.side_effect = lambda pairs, **_: [1.0 if "cuivre" in p[1] else 0.1 for p in pairs]
    return model


@pytest.fixture()
def mock_embedder() -> MagicMock:
    embedder = MagicMock(name="SentenceTransformer")
    embedder.encode.return_value.tolist.return_value = [0.0, 0.0]
    return embedder


class _FakeBM25:
    def __init__(self, corpus: list[list[str]]) -> None:
        self.corpus = corpus

    def get_scores(self, query: list[str]) -> list[float]:
        return [float(sum(t in doc for t in query)) for doc in self.corpus]


@pytest.fixture()
def rag_engine(
    mock_qdrant_client: MagicMock, mock_embedder: MagicMock, mock_cross_encoder: MagicMock
) -> HybridRAGEngine:
    return HybridRAGEngine(
        client=mock_qdrant_client, embedder=mock_embedder, reranker=mock_cross_encoder, bm25_class=_FakeBM25
    )


class FakeEngine:
    """Moteur factice pour les tests d'API : renvoie toujours le même chunk, sans calcul."""

    def __init__(self, final: list[dict] | None = None) -> None:
        self.final = [CHUNK] if final is None else final
        self.calls: list[tuple[str, dict | None, int]] = []

    def search(self, query: str, filters: dict | None = None, candidates: int = 20, top_k: int = 5) -> dict:
        self.calls.append((query, filters, top_k))
        return {"final": self.final, "timings": {"rerank": 5.0}}


@pytest.fixture()
def fake_engine() -> FakeEngine:
    return FakeEngine()


@pytest_asyncio.fixture()
async def db_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """SQLite en mémoire (aiosqlite) : mêmes modèles SQLAlchemy que PostgreSQL, zéro serveur."""
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest_asyncio.fixture()
async def async_client(
    monkeypatch: pytest.MonkeyPatch, fake_engine: FakeEngine, db_factory: async_sessionmaker[AsyncSession]
) -> AsyncIterator[httpx.AsyncClient]:
    """Client HTTP asynchrone branché directement sur l'application ASGI (pas de serveur, pas de port).

    Moteur RAG, LLM et base sont remplacés. ASGITransport n'exécute pas le `lifespan` : pas de warm-up."""
    from app.core.database import get_db_session
    from app.services import rag_engine as engine_module

    async def get_fake_engine() -> FakeEngine:
        return fake_engine

    async def save_in_memory(**kwargs: Any) -> None:
        await save_exchange(factory=db_factory, **kwargs)

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with db_factory() as session:
            yield session

    monkeypatch.setattr(routes_chat, "get_engine", get_fake_engine)
    monkeypatch.setattr(routes_chat, "save_exchange", save_in_memory)
    monkeypatch.setattr(engine_module, "stream_llm", lambda q, c: iter(["40 260 ", "M€ (orange_2024.pdf, p. 105)"]))
    app.dependency_overrides[get_db_session] = override_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture()
def llm_tokens() -> Iterator[list[str]]:
    yield ["51", " %"]
