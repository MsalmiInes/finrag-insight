"""FinRAG-Insight : API FastAPI asynchrone, DTOs Pydantic v2, streaming SSE, persistance PostgreSQL.

Lancement (depuis la racine du projet) :
    uvicorn app.main:app --reload --port 8000
Swagger : http://localhost:8000/docs
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import routes_chat, routes_system
from app.core.config import cors_origins
from app.core.database import Base, engine
from app.core.errors import register_exception_handlers
from app.models import chat as _models  # noqa: F401  (enregistre les tables avant create_all)
from app.services import rag_service

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("finrag.api")


@asynccontextmanager
async def lifespan(application: FastAPI):
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        log.info("Schéma PostgreSQL vérifié.")
    except Exception:  # noqa: BLE001
        log.exception(
            "PostgreSQL indisponible : l'API démarre, mais l'historique ne sera pas enregistré "
            "(vérifier docker compose ps et POSTGRES_* dans .env)"
        )
    warm_up = None
    if os.getenv("RAG_WARMUP", "1") != "0":
        warm_up = asyncio.create_task(rag_service.warm_up())  # le serveur répond pendant le chargement
    yield
    if warm_up is not None and not warm_up.done():
        warm_up.cancel()
    await engine.dispose()


app = FastAPI(
    title="FinRAG-Insight API",
    description="RAG financier asynchrone : recherche hybride (dense + BM25 + RRF), reranking Cross-Encoder, "
    "réponse du LLM en streaming SSE, historique PostgreSQL.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)
register_exception_handlers(app)
app.include_router(routes_system.router)
app.include_router(routes_chat.router)
