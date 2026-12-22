/** Types partagés : miroir du contrat SSE de l'API (app/schemas/chat.py, StreamChunkDTO). */

export interface Citation {
  chunk_id: string;
  document_id: string;
  /** Score Cross-Encoder normalisé entre 0 et 1. */
  score: number;
  /** Début du texte du chunk (500 caractères maximum, borné par l'API). */
  content_snippet: string;
  metadata?: Record<string, unknown>;
}

export type TimingsMs = Record<string, number>;

/** Un paquet SSE. Union discriminée sur `type` : le compilateur impose de traiter chaque cas. */
export type SseEvent =
  | { type: "status"; step?: string; message?: string }
  | { type: "sources"; citations: Citation[] }
  | { type: "token"; content: string }
  | { type: "done"; session_id?: string; total_latency_ms?: number; timings_ms?: TimingsMs }
  | { type: "error"; message?: string };

export type Societe = "all" | "lvmh" | "orange" | "totalenergies";

export type MessageStatus = "streaming" | "done" | "stopped" | "error";

export interface MessageMetrics {
  /** Délai avant le tout premier événement reçu (statut) : preuve que le serveur répond. */
  firstFeedbackMs?: number;
  /** TTFT perçu par l'utilisateur : soumission -> premier token affiché (inclut recherche + reranking). */
  ttftMs?: number;
  /** TTFT du LLM seul, mesuré par le serveur (timings_ms.ttft). */
  llmTtftMs?: number;
  /** Soumission -> fin du flux, mesuré dans le navigateur (toujours >= TTFT). */
  totalLatencyMs?: number;
  /** Durée mesurée par le serveur (total_latency_ms) : sans le réseau ni l'attente avant le traitement. */
  serverLatencyMs?: number;
  /** Durée entre le premier token et la fin du flux, mesurée côté navigateur. */
  generationMs?: number;
  tokenCount: number;
  serverTimings?: TimingsMs;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  status: MessageStatus;
  errorMessage?: string;
  metrics?: MessageMetrics;
  /** Vrai pour un message rechargé depuis l'historique (mesures détaillées non conservées). */
  replayed?: boolean;
}

export type StreamPhase = "idle" | "retrieving" | "generating" | "done" | "stopped" | "error";

export interface StreamState {
  phase: StreamPhase;
  message: string;
}

/** Question du jeu de référence, proposée dans le panneau « Questions ». */
export interface LibraryQuestion {
  id: string;
  societe: Exclude<Societe, "all">;
  question: string;
  /** Réponse attendue (ground_truth), affichée en infobulle pour contrôler la réponse. */
  expected: string;
}

/** Un message tel que renvoyé par GET /api/v1/history. */
export interface HistoryItem {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  latency_ms?: number;
  citations: Citation[];
  created_at: string;
}

/** Une conversation (regroupement des messages d'un même session_id). */
export interface SessionSummary {
  sessionId: string;
  title: string;
  lastAt: string;
  exchanges: number;
}
