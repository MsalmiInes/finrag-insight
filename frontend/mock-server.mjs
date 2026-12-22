// Serveur SSE SIMULÉ, uniquement pour développer ou tester le frontend sans le backend réel.
// Il n'interroge aucun document : le texte et les extraits renvoyés sont des données factices.
//   npm run mock          (port 8000 par défaut : arrêter uvicorn avant, ou MOCK_PORT=8001 npm run mock)
// Variables : MOCK_PORT (8000), MOCK_DELAY_MS (3000, simule recherche + reranking), MOCK_TOKEN_MS (35).
import http from "node:http";
import { randomUUID } from "node:crypto";

const PORT = Number(process.env.MOCK_PORT ?? 8000);
const DELAY = Number(process.env.MOCK_DELAY_MS ?? 3000);
const TOKEN_MS = Number(process.env.MOCK_TOKEN_MS ?? 35);
const ORIGIN = process.env.MOCK_ORIGIN ?? "http://localhost:3000";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const cors = {
  "Access-Control-Allow-Origin": ORIGIN,
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
};

const CITATIONS = [
  {
    chunk_id: "mock_p115_c1",
    document_id: "mock_lvmh_2024.pdf",
    score: 0.97,
    metadata: { page: 115, societe: "lvmh", content_type: "table" },
    content_snippet:
      "[MOCK] Extrait simulé n°1. Ce texte est factice : il sert uniquement à tester l'affichage du tiroir de sources.",
  },
  {
    chunk_id: "mock_p114_c2",
    document_id: "mock_lvmh_2024.pdf",
    score: 0.78,
    metadata: { page: 114, societe: "lvmh", content_type: "text" },
    content_snippet: "[MOCK] Extrait simulé n°2, score moyen (ambre).",
  },
  {
    chunk_id: "mock_p40_c3",
    document_id: "mock_orange_2024.pdf",
    score: 0.52,
    metadata: { page: 40, societe: "orange", content_type: "text" },
    content_snippet: "[MOCK] Extrait simulé n°3, score faible (rouge).",
  },
];
const ANSWER =
  "[MOCK] Ceci est une **réponse simulée** pour tester le streaming. Première affirmation (mock_lvmh_2024.pdf, p. 115). " +
  "Deuxième affirmation, avec une référence numérotée [2]. Troisième affirmation (mock_orange_2024.pdf, p. 40). " +
  "Source : mock_lvmh_2024.pdf, page 115 (extrait 1) et page 40 (extrait 3). Fin de la réponse simulée, aucun chiffre ici n'est réel.";

// Historique en mémoire (reproduit GET /api/v1/history : plus récent d'abord, dates UTC sans fuseau).
const naiveUtc = (ms) => new Date(ms).toISOString().replace("Z", "") + "000";
const HISTORY = [];
const remember = (session_id, role, content, created, latency_ms = null, citations = null) =>
  HISTORY.push({ id: randomUUID(), session_id, role, content, latency_ms, citations, created_at: naiveUtc(created) });
const hour = 3600_000;
remember("seed-lvmh-1", "user", "[MOCK] Question ancienne sur LVMH (conversation de départ)", Date.now() - 30 * hour);
remember(
  "seed-lvmh-1",
  "assistant",
  "[MOCK] Réponse archivée (mock_lvmh_2024.pdf, p. 115). Texte factice.",
  Date.now() - 30 * hour + 1,
  23100,
  CITATIONS,
);
remember("seed-orange-1", "user", "[MOCK] Première question Orange", Date.now() - 5 * hour);
remember(
  "seed-orange-1",
  "assistant",
  "[MOCK] Réponse Orange archivée, voir (extrait 1).",
  Date.now() - 5 * hour + 1,
  21000,
  CITATIONS,
);
remember("seed-orange-1", "user", "[MOCK] Deuxième question Orange", Date.now() - 4 * hour);
remember("seed-orange-1", "assistant", "[MOCK] Deuxième réponse Orange archivée.", Date.now() - 4 * hour + 1, 19500, CITATIONS);

const send = (res, obj) => res.write(`data: ${JSON.stringify(obj)}\n\n`);

const server = http.createServer(async (req, res) => {
  if (req.method === "OPTIONS") {
    res.writeHead(204, cors);
    return res.end();
  }

  if (req.method === "GET" && req.url === "/health") {
    res.writeHead(200, { ...cors, "Content-Type": "application/json" });
    return res.end(
      JSON.stringify({ status: "healthy", version: "mock", services: { postgresql: true, qdrant: true, rag_engine: true } }),
    );
  }

  if (req.method === "GET" && req.url?.startsWith("/api/v1/history")) {
    const q = new URL(req.url, "http://localhost").searchParams;
    const limit = Number(q.get("limit") ?? 10),
      offset = Number(q.get("offset") ?? 0),
      sid = q.get("session_id");
    if (!Number.isInteger(limit) || limit < 1 || limit > 100 || !Number.isInteger(offset) || offset < 0) {
      res.writeHead(422, { ...cors, "Content-Type": "application/json" });
      return res.end(
        JSON.stringify({
          error: "validation_error",
          detail: [{ loc: ["query", "limit"], msg: "Input should be between 1 and 100", type: "less_than_equal" }],
        }),
      );
    }
    if (process.env.MOCK_HISTORY_DOWN) {
      res.writeHead(503, { ...cors, "Content-Type": "application/json" });
      return res.end(JSON.stringify({ error: "http_error", detail: "Base de données indisponible." }));
    }
    const rows = HISTORY.filter((m) => !sid || m.session_id === sid).sort((a, b) => b.created_at.localeCompare(a.created_at));
    res.writeHead(200, { ...cors, "Content-Type": "application/json" });
    return res.end(JSON.stringify({ total: rows.length, limit, offset, items: rows.slice(offset, offset + limit) }));
  }

  if (req.method === "POST" && req.url === "/api/v1/chat/stream") {
    let raw = "";
    for await (const part of req) raw += part;
    let body = {};
    try {
      body = JSON.parse(raw);
    } catch {
      /* corps invalide */
    }

    if (typeof body.prompt !== "string" || body.prompt.trim().length < 3) {
      res.writeHead(422, { ...cors, "Content-Type": "application/json" });
      return res.end(
        JSON.stringify({
          error: "validation_error",
          detail: [{ loc: ["body", "prompt"], msg: "String should have at least 3 characters", type: "string_too_short" }],
        }),
      );
    }

    res.writeHead(200, { ...cors, "Content-Type": "text/event-stream", "Cache-Control": "no-cache", Connection: "keep-alive" });
    let closed = false;
    // res (et non req) : sur Node récent, req « close » ne signale pas la coupure du client.
    res.on("close", () => {
      if (!res.writableEnded) {
        closed = true;
        console.log("[mock] client déconnecté (Stop ou fermeture d'onglet)");
      }
    });
    console.log(
      `[mock] requête : "${body.prompt.slice(0, 60)}" session=${body.session_id} filtres=${JSON.stringify(body.filters ?? null)}`,
    );

    const t0 = Date.now();
    send(res, {
      type: "status",
      step: "retrieval",
      message: "Recherche hybride (dense + BM25 + RRF) puis reranking Cross-Encoder (simulé)...",
    });
    await sleep(DELAY);
    if (closed) return;

    if (/boom/i.test(body.prompt)) {
      send(res, { type: "error", message: "Erreur simulée par le serveur mock." });
      return res.end();
    }

    send(res, { type: "sources", citations: CITATIONS });
    send(res, { type: "status", step: "generation", message: "Génération de la réponse par le LLM..." });
    const tLlm = Date.now();
    await sleep(400); // simule le délai du premier token du LLM
    let ttft;
    for (const word of ANSWER.split(/(?<= )/)) {
      if (closed) return;
      send(res, { type: "token", content: word });
      if (ttft === undefined) ttft = Date.now() - tLlm;
      await sleep(TOKEN_MS);
    }
    const reply = ANSWER;
    const started = t0;
    remember(body.session_id ?? "anonymous", "user", body.prompt, started);
    remember(body.session_id ?? "anonymous", "assistant", reply, Date.now(), Date.now() - t0, CITATIONS);
    send(res, {
      type: "done",
      session_id: body.session_id,
      total_latency_ms: Date.now() - t0,
      timings_ms: {
        encodage: 410,
        qdrant: 95,
        bm25: 60,
        rrf: 2,
        rerank: Math.max(DELAY - 600, 100),
        ttft: ttft ?? 0,
        generation: Date.now() - tLlm,
      },
    });
    return res.end();
  }

  res.writeHead(404, cors);
  res.end();
});

server.listen(PORT, () =>
  console.log(`[mock] serveur SSE SIMULÉ sur http://localhost:${PORT} (CORS ${ORIGIN}, délai ${DELAY} ms)`),
);
