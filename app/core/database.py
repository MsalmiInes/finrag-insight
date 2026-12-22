"""Connexion asynchrone à PostgreSQL : SQLAlchemy 2.0 + asyncpg."""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import database_url


class Base(DeclarativeBase):
    pass


engine: AsyncEngine = create_async_engine(database_url(), echo=False, pool_size=10, max_overflow=20, pool_pre_ping=True)

AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Dépendance FastAPI : une session indépendante par requête, rendue au pool à la fin."""
    async with AsyncSessionLocal() as session:
        yield session
