import type { Citation, SseEvent, TimingsMs } from "./types";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function isCitation(value: unknown): value is Citation {
  return (
    isRecord(value) &&
    typeof value.chunk_id === "string" &&
    typeof value.document_id === "string" &&
    typeof value.score === "number" &&
    typeof value.content_snippet === "string"
  );
}

function toTimings(value: unknown): TimingsMs | undefined {
  if (!isRecord(value)) return undefined;
  const out: TimingsMs = {};
  for (const [key, v] of Object.entries(value)) {
    if (typeof v === "number" && Number.isFinite(v)) out[key] = v;
  }
  return out;
}

/** Valide un paquet SSE reçu du réseau. Renvoie null si le paquet est inconnu ou mal formé. */
export function parseSseEvent(raw: string): SseEvent | null {
  if (!raw) return null;
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRecord(data) || typeof data.type !== "string") return null;

  switch (data.type) {
    case "status":
      return {
        type: "status",
        step: typeof data.step === "string" ? data.step : undefined,
        message: typeof data.message === "string" ? data.message : undefined,
      };
    case "sources":
      return { type: "sources", citations: Array.isArray(data.citations) ? data.citations.filter(isCitation) : [] };
    case "token":
      return typeof data.content === "string" ? { type: "token", content: data.content } : null;
    case "done":
      return {
        type: "done",
        session_id: typeof data.session_id === "string" ? data.session_id : undefined,
        total_latency_ms: typeof data.total_latency_ms === "number" ? data.total_latency_ms : undefined,
        timings_ms: toTimings(data.timings_ms),
      };
    case "error":
      return { type: "error", message: typeof data.message === "string" ? data.message : undefined };
    default:
      return null;
  }
}

/** Transforme une réponse HTTP d'erreur (ex. 422 de l'API) en message lisible. */
export async function describeHttpError(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (isRecord(body)) {
      const detail = body.detail;
      if (Array.isArray(detail)) {
        const parts = detail.filter(isRecord).map((d) => {
          const field = Array.isArray(d.loc) ? d.loc.slice(1).join(".") : "requête";
          return `${field} : ${String(d.msg)}`;
        });
        if (parts.length > 0) return `Requête invalide (HTTP ${response.status}) — ${parts.join(" ; ")}`;
      }
      if (typeof detail === "string") return `${detail} (HTTP ${response.status})`;
      if (typeof body.message === "string") return `${body.message} (HTTP ${response.status})`;
    }
  } catch {
    /* corps non JSON : on retombe sur le statut HTTP */
  }
  return `Erreur HTTP ${response.status} ${response.statusText}`.trim();
}
