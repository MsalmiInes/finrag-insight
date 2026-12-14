"""Endpoints de chat : streaming SSE (principal) et réponse complète (évaluations, clients simples)."""
import time

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from app.schemas.chat import ChunkCitation, QueryRequest, QueryResponse
from app.services.chat_store import save_exchange
from app.services.rag_service import get_engine
from app.services.rag_stream import stream_exchange

router = APIRouter(prefix="/api/v1/chat", tags=["RAG Serving"])


@router.post("/stream", summary="Réponse en streaming SSE (token par token)")
async def chat_stream(payload: QueryRequest):
    """Flux `text/event-stream`. Chaque pulsation est `data: {"type": ..., ...}` avec `type` parmi
    `status`, `sources`, `token`, `done`, `error`.

    ```
    curl -N -X POST http://localhost:8000/api/v1/chat/stream -H "Content-Type: application/json" \\
         -d '{"prompt": "Quel est le capital social de TotalEnergies SE au 31 décembre 2024 ?", "filters": {"societe": "totalenergies"}}'
    ```
    """
    async def publisher():
        async for event in stream_exchange(payload, get_engine, save_exchange):
            yield {"data": event.to_sse()}

    return EventSourceResponse(publisher(), ping=15)


@router.post("/sync", response_model=QueryResponse, summary="Réponse complète (non streaming)")
async def chat_sync(payload: QueryRequest):
    t0 = time.perf_counter()
    tokens: list[str] = []
    citations: list[ChunkCitation] = []
    async for event in stream_exchange(payload, get_engine, save_exchange):
        if event.type == "token":
            tokens.append(event.content or "")
        elif event.type == "sources":
            citations = event.citations or []
        elif event.type == "error":
            raise HTTPException(status_code=503, detail=event.message)
    return QueryResponse(session_id=payload.session_id, query=payload.prompt, response="".join(tokens).strip(),
                         citations=citations, latency_ms=round((time.perf_counter() - t0) * 1000, 2))
