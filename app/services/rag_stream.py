"""Orchestration asynchrone du RAG : recherche hybride + reranking, puis streaming des tokens du LLM.

Le moteur de la séance 3 (HybridRAGEngine, stream_llm) est synchrone et bloquant. Il est donc exécuté
dans des threads (asyncio.to_thread / run_in_executor) pour ne jamais bloquer la boucle d'événements.
Ce module ne dépend ni de FastAPI ni de SQLAlchemy : il se teste seul.
"""

import asyncio
import contextlib
import logging
import time
import urllib.error
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from typing import Any

from app.schemas.chat import ChunkCitation, QueryRequest, StreamChunkDTO, utcnow
from app.services import rag_engine

log = logging.getLogger("finrag.stream")

NO_ANSWER = "Je ne trouve pas cette information dans les documents."


async def aiter_sync(iterator: Iterator[str]) -> AsyncIterator[str]:
    """Parcourt un itérateur bloquant (flux HTTP du LLM) sans bloquer la boucle asyncio."""
    loop = asyncio.get_running_loop()
    try:
        while True:
            item = await loop.run_in_executor(None, next, iterator, None)
            if item is None:
                return
            yield item
    finally:
        close = getattr(iterator, "close", None)
        if close:
            with contextlib.suppress(ValueError):  # générateur encore en cours d'exécution dans son thread
                close()


def to_citation(chunk: dict) -> ChunkCitation:
    score = chunk.get("score_cross", chunk.get("score_rrf", 0.0))
    score = 0.0 if score != score else min(max(float(score), 0.0), 1.0)  # NaN -> 0, borné à [0, 1]
    meta = {k: chunk[k] for k in ("page", "societe", "content_type") if k in chunk}
    return ChunkCitation(
        chunk_id=str(chunk.get("chunk_id", "?")),
        document_id=str(chunk.get("source") or chunk.get("doc_id") or "?"),
        score=score,
        content_snippet=" ".join(str(chunk.get("content", "")).split())[:500],
        metadata=meta,
    )


def public_error(exc: Exception) -> str:
    """Message d'erreur sûr à montrer au client (jamais de stack trace ni de clé)."""
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 429:
            return "Le fournisseur LLM limite le débit (HTTP 429) : réessayer dans une minute."
        return f"Le fournisseur LLM a répondu HTTP {exc.code}."
    if isinstance(exc, (urllib.error.URLError, TimeoutError)):
        return "Fournisseur LLM injoignable."
    if isinstance(exc, RuntimeError) and "LLM_" in str(exc):
        return "LLM non configuré : renseigner LLM_BASE_URL, LLM_API_KEY et LLM_MODEL dans .env."
    return "Erreur interne pendant le traitement de la requête."


async def generate_events(
    payload: QueryRequest,
    engine_provider: Callable[[], Awaitable[Any]],
    llm_stream: Callable[[str, list[dict]], Iterator[str]] | None = None,
) -> AsyncIterator[StreamChunkDTO]:
    """Émet : status -> sources -> token... -> done (ou error)."""
    t0 = time.perf_counter()
    llm = llm_stream or rag_engine.stream_llm
    try:
        yield StreamChunkDTO(
            type="status",
            step="retrieval",
            message="Recherche hybride (dense + BM25 + RRF) puis reranking Cross-Encoder "
            "(environ 30 s sur CPU ; le premier appel charge aussi le moteur)...",
        )
        engine = await engine_provider()
        result = await asyncio.to_thread(engine.search, payload.prompt, payload.filters, top_k=payload.top_k)
        chunks = result["final"]
        timings = dict(result.get("timings", {}))

        yield StreamChunkDTO(type="sources", citations=[to_citation(c) for c in chunks])
        yield StreamChunkDTO(type="status", step="generation", message="Génération de la réponse par le LLM...")

        if not chunks:
            yield StreamChunkDTO(type="token", content=NO_ANSWER)
        else:
            t_llm = time.perf_counter()
            first = True
            async for token in aiter_sync(llm(payload.prompt, chunks)):
                if first:
                    timings["ttft"] = (time.perf_counter() - t_llm) * 1000
                    first = False
                yield StreamChunkDTO(type="token", content=token)
            timings["generation"] = (time.perf_counter() - t_llm) * 1000

        yield StreamChunkDTO(
            type="done",
            session_id=payload.session_id,
            total_latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            timings_ms={k: round(v, 1) for k, v in timings.items()},
        )
    except Exception as exc:  # noqa: BLE001 - toute erreur devient un événement « error » normalisé
        log.exception("Échec du traitement de la requête (session %s)", payload.session_id)
        yield StreamChunkDTO(type="error", message=public_error(exc))


async def stream_exchange(
    payload: QueryRequest,
    engine_provider: Callable[[], Awaitable[Any]],
    save: Callable[..., Awaitable[None]] | None = None,
    llm_stream: Callable[[str, list[dict]], Iterator[str]] | None = None,
) -> AsyncIterator[StreamChunkDTO]:
    """generate_events + persistance. La sauvegarde a lieu juste avant l'événement « done » ;
    un échec de la base est journalisé mais n'interrompt pas la réponse déjà générée."""
    started = utcnow()
    tokens: list[str] = []
    citations: list[ChunkCitation] = []
    async for event in generate_events(payload, engine_provider, llm_stream):
        if event.type == "sources":
            citations = event.citations or []
        elif event.type == "token":
            tokens.append(event.content or "")
        elif event.type == "done" and save is not None:
            try:
                await save(
                    session_id=payload.session_id,
                    prompt=payload.prompt,
                    answer="".join(tokens),
                    citations=citations,
                    latency_ms=event.total_latency_ms,
                    started_at=started,
                )
            except Exception:  # noqa: BLE001
                log.exception("Persistance impossible (session %s)", payload.session_id)
        yield event
