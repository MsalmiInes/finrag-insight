import { HISTORY_URL } from "./config";
import { describeHttpError, isCitation } from "./sse";
import type { ChatMessage, HistoryItem, SessionSummary } from "./types";

/** Maximum accepté par l'API (Query le=100). */
export const HISTORY_PAGE_SIZE = 100;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function toItem(value: unknown): HistoryItem | null {
  if (!isRecord(value)) return null;
  const { id, session_id, role, content, created_at, latency_ms, citations } = value;
  if (typeof id !== "string" || typeof session_id !== "string" || typeof content !== "string" || typeof created_at !== "string")
    return null;
  if (role !== "user" && role !== "assistant") return null;
  return {
    id,
    session_id,
    role,
    content,
    created_at,
    latency_ms: typeof latency_ms === "number" ? latency_ms : undefined,
    citations: Array.isArray(citations) ? citations.filter(isCitation) : [],
  };
}

export interface HistoryPage {
  total: number;
  items: HistoryItem[];
}

export async function fetchHistoryPage(params: {
  limit?: number;
  offset?: number;
  sessionId?: string;
  signal?: AbortSignal;
}): Promise<HistoryPage> {
  const query = new URLSearchParams({ limit: String(params.limit ?? HISTORY_PAGE_SIZE), offset: String(params.offset ?? 0) });
  if (params.sessionId) query.set("session_id", params.sessionId);

  const response = await fetch(`${HISTORY_URL}?${query.toString()}`, { cache: "no-store", signal: params.signal });
  if (!response.ok) throw new Error(await describeHttpError(response));

  const body: unknown = await response.json();
  if (!isRecord(body) || !Array.isArray(body.items)) throw new Error("Réponse d'historique invalide.");
  const items = body.items.map(toItem).filter((item): item is HistoryItem => item !== null);
  return { total: typeof body.total === "number" ? body.total : items.length, items };
}

/** created_at est une date UTC « naïve » (sans fuseau) : on force UTC avant de l'afficher en heure locale. */
export function parseUtc(value: string): Date {
  return new Date(/[zZ]|[+-]\d{2}:?\d{2}$/.test(value) ? value : `${value}Z`);
}

export function formatDate(value: string): string {
  const date = parseUtc(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString("fr-FR", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

/** Ordre chronologique ; à égalité d'horodatage la question précède la réponse. */
function chronological(items: HistoryItem[]): HistoryItem[] {
  return [...items].sort((a, b) => {
    const delta = parseUtc(a.created_at).getTime() - parseUtc(b.created_at).getTime();
    if (delta !== 0) return delta;
    return a.role === b.role ? 0 : a.role === "user" ? -1 : 1;
  });
}

/** Regroupe les messages par session_id, conversations les plus récentes d'abord. */
export function groupSessions(items: HistoryItem[]): SessionSummary[] {
  const bySession = new Map<string, HistoryItem[]>();
  for (const item of items) {
    const list = bySession.get(item.session_id);
    if (list) list.push(item);
    else bySession.set(item.session_id, [item]);
  }
  const sessions: SessionSummary[] = [];
  for (const [sessionId, list] of bySession) {
    const ordered = chronological(list);
    const firstQuestion = ordered.find((m) => m.role === "user");
    const last = ordered[ordered.length - 1];
    sessions.push({
      sessionId,
      title: firstQuestion?.content ?? "(conversation sans question)",
      lastAt: last ? last.created_at : "",
      exchanges: ordered.filter((m) => m.role === "user").length,
    });
  }
  return sessions.sort((a, b) => parseUtc(b.lastAt).getTime() - parseUtc(a.lastAt).getTime());
}

/** Messages d'une conversation de l'historique, prêts à être affichés (lecture seule). */
export function toChatMessages(items: HistoryItem[]): ChatMessage[] {
  return chronological(items).map((item) => ({
    id: `hist-${item.id}`,
    role: item.role,
    content: item.content,
    citations: item.role === "assistant" ? item.citations : [],
    status: "done" as const,
    replayed: true,
    metrics:
      item.role === "assistant" && item.latency_ms !== undefined
        ? { totalLatencyMs: Math.round(item.latency_ms), tokenCount: 0 }
        : undefined,
  }));
}

/** Charge tous les messages d'une conversation (pagination automatique, 5 pages maximum). */
export async function fetchSessionMessages(sessionId: string, signal?: AbortSignal): Promise<ChatMessage[]> {
  const collected: HistoryItem[] = [];
  for (let page = 0; page < 5; page += 1) {
    const { total, items } = await fetchHistoryPage({ sessionId, offset: collected.length, signal });
    collected.push(...items);
    if (collected.length >= total || items.length === 0) break;
  }
  return toChatMessages(collected);
}
