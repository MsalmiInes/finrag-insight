"""Configuration lue dans l'environnement (.env). Aucun secret n'est écrit dans le code."""

import os
from urllib.parse import quote_plus

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass


def database_url() -> str:
    """URL asyncpg. DATABASE_URL l'emporte ; sinon elle est composée à partir des variables POSTGRES_*."""
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        return url
    user = quote_plus(os.getenv("POSTGRES_USER", "postgres"))
    password = quote_plus(os.getenv("POSTGRES_PASSWORD", ""))
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    name = os.getenv("POSTGRES_DB", "finrag")
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{name}"


def cors_origins() -> list[str]:
    """Origines autorisées (frontend). Jamais « * »."""
    raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:8501")
    return [o.strip() for o in raw.split(",") if o.strip()]
