"""Tests de la logique de streaming et des DTOs (moteur et LLM factices : ni Qdrant, ni réseau, ni base)."""

import asyncio
import urllib.error
from email.message import Message

import pytest
from pydantic import ValidationError

from app.schemas.chat import QueryRequest, StreamChunkDTO
from app.services.rag_stream import NO_ANSWER, aiter_sync, generate_events, public_error, stream_exchange, to_citation

CHUNKS = [
    {
        "chunk_id": "lvmh_2024_p16_c1",
        "source": "lvmh_2024.pdf",
        "page": 16,
        "societe": "lvmh",
        "content_type": "table",
        "content": "Mode et   Maroquinerie | 51 %",
        "score_cross": 0.97,
    },
    {
        "chunk_id": "lvmh_2024_p13_c2",
        "source": "lvmh_2024.pdf",
        "page": 13,
        "societe": "lvmh",
        "content_type": "text",
        "content": "Scope 1 : 117 510 tCO2e",
        "score_cross": 1.7,
    },  # hors bornes
]


class FakeEngine:
    def __init__(self, final=None):
        self.final = CHUNKS if final is None else final
        self.calls = []

    def search(self, query, filters=None, candidates=20, top_k=5):
        self.calls.append((query, filters, top_k))
        return {"final": self.final, "timings": {"rerank": 12.0}}


def provider(engine):
    async def get():
        return engine

    return get


def fake_llm(tokens):
    def llm(question, chunks):
        yield from tokens

    return llm


def collect(agen):
    async def run():
        return [e async for e in agen]

    return asyncio.run(run())


def test_event_order_and_content():
    engine = FakeEngine()
    payload = QueryRequest(prompt="Part du scope 3 ?", session_id="s-1", top_k=2, filters={"societe": "LVMH"})
    events = collect(generate_events(payload, provider(engine), fake_llm(["51", " %"])))
    assert [e.type for e in events] == ["status", "sources", "status", "token", "token", "done"]
    assert "".join(e.content for e in events if e.type == "token") == "51 %"
    assert engine.calls == [("Part du scope 3 ?", {"societe": "lvmh"}, 2)]  # filtre normalisé, top_k transmis
    done = events[-1]
    assert done.session_id == "s-1" and done.total_latency_ms >= 0
    assert {"rerank", "ttft", "generation"} <= set(done.timings_ms)


def test_citations_are_bounded_and_clean():
    cite = to_citation(CHUNKS[1])
    assert cite.score == 1.0  # borné à [0, 1]
    assert to_citation(CHUNKS[0]).content_snippet == "Mode et Maroquinerie | 51 %"
    assert to_citation(CHUNKS[0]).metadata == {"page": 16, "societe": "lvmh", "content_type": "table"}
    assert to_citation({"chunk_id": "x", "content": "t", "score_cross": float("nan")}).score == 0.0


def test_no_chunks_means_no_llm_call():
    def llm(question, chunks):
        raise AssertionError("le LLM ne doit pas être appelé sans extrait")
        yield  # pragma: no cover

    events = collect(generate_events(QueryRequest(prompt="Question sans réponse"), provider(FakeEngine([])), llm))
    assert [e.type for e in events if e.type == "token"] == ["token"]
    assert next(e for e in events if e.type == "token").content == NO_ANSWER
    assert events[-1].type == "done"


def test_llm_failure_becomes_error_event_without_secrets():
    def llm(question, chunks):
        raise urllib.error.HTTPError("https://api.example/chat", 429, "Too Many Requests", Message(), None)
        yield  # pragma: no cover

    events = collect(generate_events(QueryRequest(prompt="Une question"), provider(FakeEngine()), llm))
    assert events[-1].type == "error"
    assert "429" in events[-1].message and "http" not in events[-1].message.lower().replace("http 429", "")


def test_engine_failure_becomes_error_event():
    async def broken():
        raise ConnectionError("qdrant down: secret-host:6333")

    events = collect(generate_events(QueryRequest(prompt="Une question"), broken, fake_llm(["x"])))
    assert events[-1].type == "error"
    assert "secret-host" not in events[-1].message


def test_public_error_messages():
    assert "LLM_API_KEY" in public_error(RuntimeError("Renseigner LLM_BASE_URL, LLM_API_KEY et LLM_MODEL"))
    assert "injoignable" in public_error(urllib.error.URLError("dns"))
    assert public_error(ValueError("détail interne")) == "Erreur interne pendant le traitement de la requête."


def test_persistence_called_once_before_done():
    saved, order = [], []

    async def save(**kwargs):
        saved.append(kwargs)
        order.append("save")

    async def run():
        async for e in stream_exchange(
            QueryRequest(prompt="Une question", session_id="abc"), provider(FakeEngine()), save, fake_llm(["a", "b"])
        ):
            order.append(e.type)

    asyncio.run(run())
    assert len(saved) == 1
    assert saved[0]["answer"] == "ab" and saved[0]["session_id"] == "abc"
    assert [c.chunk_id for c in saved[0]["citations"]] == ["lvmh_2024_p16_c1", "lvmh_2024_p13_c2"]
    assert order.index("save") == order.index("done") - 1  # sauvegarde juste avant « done »


def test_persistence_failure_does_not_break_the_stream():
    async def save(**kwargs):
        raise OSError("base indisponible")

    events = collect(
        stream_exchange(QueryRequest(prompt="Une question"), provider(FakeEngine()), save, fake_llm(["ok"]))
    )
    assert events[-1].type == "done"


def test_no_persistence_on_error():
    saved = []

    async def save(**kwargs):
        saved.append(kwargs)

    def llm(question, chunks):
        raise RuntimeError("boom")
        yield  # pragma: no cover

    collect(stream_exchange(QueryRequest(prompt="Une question"), provider(FakeEngine()), save, llm))
    assert saved == []


def test_aiter_sync_does_not_block_the_loop():
    import time

    def slow():
        for i in range(3):
            time.sleep(0.05)
            yield str(i)

    async def run():
        ticks = 0

        async def ticker():
            nonlocal ticks
            while True:
                await asyncio.sleep(0.01)
                ticks += 1

        task = asyncio.create_task(ticker())
        out = [t async for t in aiter_sync(slow())]
        task.cancel()
        return out, ticks

    out, ticks = asyncio.run(run())
    assert out == ["0", "1", "2"]
    assert ticks >= 5  # la boucle a continué de tourner pendant les attentes du générateur bloquant


@pytest.mark.parametrize(
    "bad",
    [
        {"prompt": ""},
        {"prompt": "  "},
        {"prompt": "ab"},
        {"prompt": "x" * 2001},
        {"prompt": "Question valide", "top_k": 0},
        {"prompt": "Question valide", "top_k": 21},
        {"prompt": "Question valide", "extra": 1},
        {"prompt": "Question valide", "session_id": "a b"},
        {"prompt": "Question valide", "filters": {"page": "3"}},
    ],
)
def test_invalid_requests_rejected(bad):
    with pytest.raises(ValidationError):
        QueryRequest(**bad)


def test_valid_request_defaults():
    req = QueryRequest(prompt="  Quelle question ?  ")
    assert req.prompt == "Quelle question ?" and req.top_k == 5 and req.filters is None and req.session_id
    assert QueryRequest(prompt="Valide", session_id="test-123").session_id == "test-123"


def test_stream_dto_omits_empty_fields():
    assert StreamChunkDTO(type="token", content="Le ").to_sse() == '{"type":"token","content":"Le "}'
