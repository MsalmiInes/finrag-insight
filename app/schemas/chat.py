"""DTOs Pydantic v2 de l'API : entrées validées strictement, sorties au format garanti."""
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

ALLOWED_FILTERS = {"societe", "source", "content_type"}


def utcnow() -> datetime:
    """Date UTC sans fuseau (colonnes DateTime « naïves » de PostgreSQL)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ChunkCitation(BaseModel):
    """Un extrait retenu après reranking et cité dans la réponse."""
    model_config = ConfigDict(frozen=True)

    chunk_id: str = Field(..., description="Identifiant du chunk dans Qdrant")
    document_id: str = Field(..., description="Fichier source")
    score: float = Field(..., ge=0.0, le=1.0, description="Score Cross-Encoder (ou RRF)")
    content_snippet: str = Field(..., max_length=500, description="Début du texte du chunk")
    metadata: dict[str, Any] = Field(default_factory=dict, description="page, societe, content_type")


class QueryRequest(BaseModel):
    """Requête de chat validée. Tout champ inconnu ou hors limites est rejeté (HTTP 422)."""
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"example": {"prompt": "Quelle part des émissions de GES du scope 3 de LVMH en 2024 provient "
                                                 "du groupe d'activités Mode et Maroquinerie ?",
                                       "session_id": "demo-lvmh-1", "top_k": 5,
                                       "filters": {"societe": "lvmh"}}},
    )

    session_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=64,
                            pattern=r"^[A-Za-z0-9_-]+$", description="Identifiant de session")
    prompt: str = Field(..., min_length=3, max_length=2000, description="Question de l'utilisateur")
    top_k: int = Field(default=5, ge=1, le=20, description="Nombre d'extraits envoyés au LLM après reranking")
    filters: dict[str, str] | None = Field(default=None, description="Filtre de métadonnées, ex. {\"societe\": \"orange\"}")

    @field_validator("filters")
    @classmethod
    def check_filters(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if not value:
            return None
        unknown = set(value) - ALLOWED_FILTERS
        if unknown:
            raise ValueError(f"Filtres non autorisés : {sorted(unknown)} (autorisés : {sorted(ALLOWED_FILTERS)})")
        return {k: (v.strip().lower() if k == "societe" else v.strip()) for k, v in value.items()}


class StreamChunkDTO(BaseModel):
    """Une « pulsation » SSE. Le champ `type` détermine les autres champs présents."""
    type: Literal["status", "sources", "token", "done", "error"]
    step: str | None = None
    message: str | None = None
    content: str | None = None
    citations: list[ChunkCitation] | None = None
    session_id: str | None = None
    total_latency_ms: float | None = None
    timings_ms: dict[str, float] | None = None

    def to_sse(self) -> str:
        return self.model_dump_json(exclude_none=True)


class QueryResponse(BaseModel):
    """Réponse complète (endpoint non-streaming)."""
    session_id: str
    query: str
    response: str
    citations: list[ChunkCitation] = Field(default_factory=list)
    latency_ms: float
    timestamp: datetime = Field(default_factory=utcnow)


class HealthCheckResponse(BaseModel):
    status: str = Field(..., examples=["healthy", "degraded"])
    version: str = "1.0.0"
    services: dict[str, bool] = Field(..., description="Disponibilité de PostgreSQL, Qdrant et du moteur RAG")
    timestamp: datetime = Field(default_factory=utcnow)


class HistoryMessage(BaseModel):
    id: str
    session_id: str
    role: str
    content: str
    latency_ms: float | None = None
    citations: list[dict[str, Any]] | None = None
    created_at: datetime


class HistoryResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[HistoryMessage]


class ErrorResponse(BaseModel):
    error: str
    detail: Any
