/** Configuration du client. NEXT_PUBLIC_API_URL est lue au démarrage de `next dev`. */
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");
export const STREAM_URL = `${API_URL}/api/v1/chat/stream`;
export const HEALTH_URL = `${API_URL}/health`;
export const HISTORY_URL = `${API_URL}/api/v1/history`;

/** Nombre d'extraits envoyés au LLM après reranking (borné à 1..20 côté API). */
export const TOP_K = 5;
/** Longueur minimale du prompt acceptée par l'API. */
export const PROMPT_MIN_LENGTH = 3;
/** Longueur maximale du prompt acceptée par l'API (min 3, max 2000). */
export const PROMPT_MAX_LENGTH = 2000;
