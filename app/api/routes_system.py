"""Santé du service et historique des conversations."""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.schemas.chat import HealthCheckResponse, HistoryMessage, HistoryResponse
from app.services.chat_store import list_history
from app.services.health import check_postgres, check_qdrant
from app.services.rag_service import engine_ready

router = APIRouter()


@router.get("/health", response_model=HealthCheckResponse, tags=["Observabilité"], summary="Santé de l'API")
async def health():
    """200 avec `healthy` si tout répond, `degraded` sinon (le détail est dans `services`)."""
    postgres, qdrant = await asyncio.gather(check_postgres(), check_qdrant())
    services = {"postgresql": postgres, "qdrant": qdrant, "rag_engine": engine_ready()}
    return HealthCheckResponse(status="healthy" if all(services.values()) else "degraded", services=services)


@router.get(
    "/api/v1/history",
    response_model=HistoryResponse,
    tags=["Historique"],
    summary="Historique paginé (messages les plus récents d'abord)",
)
async def history(
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session_id: str | None = Query(None, max_length=64),
    db: AsyncSession = Depends(get_db_session),
):
    try:
        total, rows = await list_history(db, limit, offset, session_id)
    except (SQLAlchemyError, OSError) as exc:
        raise HTTPException(status_code=503, detail="Base de données indisponible.") from exc
    items = [
        HistoryMessage(
            id=r.id,
            session_id=r.session_id,
            role=r.role,
            content=r.content,
            latency_ms=r.latency_ms,
            citations=r.citations_data,
            created_at=r.created_at,
        )
        for r in rows
    ]
    return HistoryResponse(total=total, limit=limit, offset=offset, items=items)
