"""Persistance asynchrone des conversations (SQLAlchemy 2.0 + asyncpg)."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import AsyncSessionLocal
from app.models.chat import ChatMessageModel, ChatSessionModel
from app.schemas.chat import ChunkCitation, utcnow


async def save_exchange(
    *,
    session_id: str,
    prompt: str,
    answer: str,
    citations: list[ChunkCitation],
    latency_ms: float | None,
    started_at: datetime,
    factory: async_sessionmaker[AsyncSession] | None = None,
) -> None:
    """Enregistre la question, la réponse agrégée et les chunks cités, dans une seule transaction."""
    factory = factory or AsyncSessionLocal
    async with factory() as session, session.begin():
        if await session.get(ChatSessionModel, session_id) is None:
            session.add(ChatSessionModel(id=session_id, title=prompt[:80]))
            await session.flush()
        session.add_all(
            [
                ChatMessageModel(session_id=session_id, role="user", content=prompt, created_at=started_at),
                ChatMessageModel(
                    session_id=session_id,
                    role="assistant",
                    content=answer,
                    latency_ms=latency_ms,
                    citations_data=[c.model_dump() for c in citations],
                    created_at=utcnow(),
                ),
            ]
        )


async def list_history(
    session: AsyncSession, limit: int, offset: int, session_id: str | None = None
) -> tuple[int, list[ChatMessageModel]]:
    """Messages les plus récents d'abord, paginés."""
    query = select(ChatMessageModel).order_by(ChatMessageModel.created_at.desc()).limit(limit).offset(offset)
    count = select(func.count()).select_from(ChatMessageModel)
    if session_id:
        query = query.where(ChatMessageModel.session_id == session_id)
        count = count.where(ChatMessageModel.session_id == session_id)
    total = (await session.execute(count)).scalar_one()
    rows = (await session.execute(query)).scalars().all()
    return total, list(rows)
