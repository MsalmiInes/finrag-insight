"""Cycle de vie du moteur RAG : chargé une seule fois (environ 1 minute), partagé par toutes les requêtes."""

import asyncio
import logging

log = logging.getLogger("finrag.rag")

_engine = None
_lock: asyncio.Lock | None = None


def engine_ready() -> bool:
    return _engine is not None


def _build_engine():
    from app.services.rag_engine import HybridRAGEngine

    engine = HybridRAGEngine()
    engine.search("préchauffage", candidates=2)  # réchauffe les modèles
    return engine


async def get_engine():
    """Charge le moteur dans un thread au premier appel ; les appels suivants le réutilisent."""
    global _engine, _lock
    if _engine is not None:
        return _engine
    if _lock is None:
        _lock = asyncio.Lock()
    async with _lock:
        if _engine is None:
            log.info("Chargement du moteur RAG...")
            _engine = await asyncio.to_thread(_build_engine)
            log.info("Moteur RAG prêt (%d chunks).", len(_engine.docs))
    return _engine


async def warm_up() -> None:
    """Lancé en tâche de fond au démarrage : le serveur répond tout de suite, le moteur charge en parallèle."""
    try:
        await get_engine()
    except Exception:  # noqa: BLE001
        log.exception("Échec du préchargement du moteur RAG (il sera retenté à la première requête)")
