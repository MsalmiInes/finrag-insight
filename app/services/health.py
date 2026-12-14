"""Sondes de disponibilité (PostgreSQL, Qdrant), avec délai maximal pour ne jamais bloquer /health."""
import asyncio
import os

from sqlalchemy import text

from app.core.database import engine


async def check_postgres() -> bool:
    async def _probe() -> bool:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True

    try:
        return await asyncio.wait_for(_probe(), timeout=3)
    except Exception:  # noqa: BLE001
        return False


def _qdrant_probe() -> bool:
    from qdrant_client import QdrantClient

    client = QdrantClient(host=os.getenv("QDRANT_HOST", "localhost"),
                          port=int(os.getenv("QDRANT_REST_PORT", 6333)), timeout=3)
    client.get_collections()
    return True


async def check_qdrant() -> bool:
    try:
        return await asyncio.wait_for(asyncio.to_thread(_qdrant_probe), timeout=5)
    except Exception:  # noqa: BLE001
        return False
