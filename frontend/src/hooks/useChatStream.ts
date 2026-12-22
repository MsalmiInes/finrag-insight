"use client";

/**
 * Hook de consommation du flux SSE (POST) de l'API RAG.
 *
 * Choix d'architecture :
 *  - fetch-event-source (et non EventSource) : seul moyen d'envoyer un POST JSON avec en-têtes.
 *  - Les tokens arrivent à 30-60/s. Un setState par token provoquerait 30-60 rendus par seconde :
 *    on les accumule dans un useRef (bufferRef) et on ne vide ce tampon qu'une fois par image
 *    d'écran (requestAnimationFrame), soit au plus 60 rendus/s, et un seul message est modifié.
 *  - AbortController : le bouton Stop ferme la connexion HTTP ; le serveur annule alors son générateur.
 *  - openWhenHidden: true : par défaut la bibliothèque coupe puis RELANCE la requête quand l'onglet est
 *    masqué, ce qui renverrait la question (et 30 s de calcul) à chaque changement d'onglet.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { fetchEventSource } from "@microsoft/fetch-event-source";

import { API_URL, STREAM_URL, TOP_K } from "@/lib/config";
import { describeHttpError, parseSseEvent } from "@/lib/sse";
import type { ChatMessage, Citation, MessageMetrics, Societe, StreamState } from "@/lib/types";

/** Erreur définitive : empêche toute reconnexion automatique de la bibliothèque. */
class FatalStreamError extends Error {}

const IDLE_STATE: StreamState = { phase: "idle", message: "" };

export interface UseChatStream {
  messages: ChatMessage[];
  streamState: StreamState;
  isBusy: boolean;
  /** session_id courant (null avant le premier envoi) : les échanges y sont rattachés dans PostgreSQL. */
  activeSessionId: string | null;
  selectedCitation: Citation | null;
  setSelectedCitation: (citation: Citation | null) => void;
  sendMessage: (prompt: string, societe?: Societe) => Promise<void>;
  stopGeneration: () => void;
  retry: () => void;
  /** Vide la conversation et repart sur un nouveau session_id. Sans effet pendant une génération. */
  newConversation: () => void;
  /** Affiche une conversation de l'historique ; les nouvelles questions y seront ajoutées. */
  loadConversation: (sessionId: string, loaded: ChatMessage[]) => void;
}

function newId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function toErrorMessage(err: unknown): string {
  if (err instanceof FatalStreamError) return err.message;
  if (err instanceof TypeError) {
    return `Serveur injoignable (${API_URL}). Vérifier que l'API tourne et que l'origine du frontend est autorisée par le CORS.`;
  }
  return err instanceof Error && err.message ? err.message : "Erreur inconnue.";
}

export function useChatStream(endpoint: string = STREAM_URL): UseChatStream {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streamState, setStreamState] = useState<StreamState>(IDLE_STATE);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [selectedCitation, setSelectedCitation] = useState<Citation | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const bufferRef = useRef("");
  const rafRef = useRef<number | null>(null);
  const activeIdRef = useRef<string | null>(null);
  const sessionIdRef = useRef<string | null>(null);
  const lastRequestRef = useRef<{ prompt: string; societe: Societe } | null>(null);

  const patchMessage = useCallback((id: string, patch: (m: ChatMessage) => ChatMessage) => {
    setMessages((prev) => prev.map((m) => (m.id === id ? patch(m) : m)));
  }, []);

  /** Vide le tampon de tokens dans le message en cours (un seul setState pour tout le lot). */
  const flushBuffer = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    const chunk = bufferRef.current;
    const id = activeIdRef.current;
    if (!chunk || !id) return;
    bufferRef.current = "";
    patchMessage(id, (m) => ({ ...m, content: m.content + chunk }));
  }, [patchMessage]);

  const scheduleFlush = useCallback(() => {
    if (rafRef.current !== null) return;
    rafRef.current = requestAnimationFrame(() => {
      rafRef.current = null;
      flushBuffer();
    });
  }, [flushBuffer]);

  const stopGeneration = useCallback(() => {
    const controller = abortRef.current;
    if (!controller) return;
    controller.abort(); // coupe la connexion HTTP : plus aucun token n'arrivera
    abortRef.current = null;
    flushBuffer();
    const id = activeIdRef.current;
    if (id) patchMessage(id, (m) => ({ ...m, status: "stopped" }));
    setStreamState({ phase: "stopped", message: "Génération interrompue." });
  }, [flushBuffer, patchMessage]);

  const sendMessage = useCallback(
    async (prompt: string, societe: Societe = "all") => {
      const text = prompt.trim();
      if (!text || abortRef.current) return; // une seule génération à la fois

      let sessionId = sessionIdRef.current;
      if (sessionId === null) {
        sessionId = `web-${crypto.randomUUID()}`;
        sessionIdRef.current = sessionId;
        setActiveSessionId(sessionId);
      }

      const controller = new AbortController();
      abortRef.current = controller;
      const assistantId = newId("asst");
      activeIdRef.current = assistantId;
      bufferRef.current = "";
      lastRequestRef.current = { prompt: text, societe };

      setMessages((prev) => [
        ...prev,
        { id: newId("user"), role: "user", content: text, citations: [], status: "done" },
        { id: assistantId, role: "assistant", content: "", citations: [], status: "streaming" },
      ]);
      setStreamState({ phase: "retrieving", message: "Connexion au serveur..." });

      const t0 = performance.now();
      let firstFeedbackMs: number | undefined;
      let firstTokenAt: number | null = null;
      let tokenCount = 0;
      let finished = false;

      const fail = (message: string) => {
        finished = true;
        flushBuffer();
        patchMessage(assistantId, (m) => ({ ...m, status: "error", errorMessage: message }));
        setStreamState({ phase: "error", message });
      };

      try {
        await fetchEventSource(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
          body: JSON.stringify({
            prompt: text,
            session_id: sessionId,
            top_k: TOP_K,
            ...(societe !== "all" ? { filters: { societe } } : {}),
          }),
          signal: controller.signal,
          openWhenHidden: true,

          async onopen(response) {
            const contentType = response.headers.get("content-type") ?? "";
            if (response.ok && contentType.includes("text/event-stream")) return;
            throw new FatalStreamError(await describeHttpError(response));
          },

          onmessage(ev) {
            if (controller.signal.aborted) return;
            const event = parseSseEvent(ev.data);
            if (!event) return;
            if (firstFeedbackMs === undefined) firstFeedbackMs = Math.round(performance.now() - t0);

            switch (event.type) {
              case "status":
                setStreamState({
                  phase: event.step === "generation" ? "generating" : "retrieving",
                  message: event.message ?? "Traitement en cours...",
                });
                break;
              case "sources":
                patchMessage(assistantId, (m) => ({ ...m, citations: event.citations }));
                break;
              case "token":
                if (!event.content) break;
                if (firstTokenAt === null) {
                  firstTokenAt = performance.now();
                  setStreamState({ phase: "generating", message: "Génération en cours..." });
                }
                tokenCount += 1;
                bufferRef.current += event.content;
                scheduleFlush();
                break;
              case "done": {
                finished = true;
                flushBuffer();
                const now = performance.now();
                const metrics: MessageMetrics = {
                  firstFeedbackMs,
                  ttftMs: firstTokenAt !== null ? Math.round(firstTokenAt - t0) : undefined,
                  llmTtftMs: event.timings_ms?.ttft,
                  totalLatencyMs: Math.round(now - t0),
                  serverLatencyMs: event.total_latency_ms !== undefined ? Math.round(event.total_latency_ms) : undefined,
                  generationMs: firstTokenAt !== null ? Math.round(now - firstTokenAt) : undefined,
                  tokenCount,
                  serverTimings: event.timings_ms,
                };
                patchMessage(assistantId, (m) => ({ ...m, status: "done", metrics }));
                setStreamState({ phase: "done", message: "Génération terminée." });
                break;
              }
              case "error":
                fail(event.message ?? "Erreur renvoyée par le serveur.");
                break;
            }
          },

          onclose() {
            // Le serveur a fermé sans « done » ni « error » : sans ce throw, la bibliothèque relancerait la requête.
            if (!finished && !controller.signal.aborted) {
              throw new FatalStreamError("Connexion fermée avant la fin de la réponse.");
            }
          },

          onerror(err: unknown) {
            throw err; // jamais de reconnexion automatique : relancer une requête RAG coûte ~30 s
          },
        });
      } catch (err: unknown) {
        if (!controller.signal.aborted) fail(toErrorMessage(err));
      } finally {
        if (abortRef.current === controller) abortRef.current = null;
      }
    },
    [endpoint, flushBuffer, patchMessage, scheduleFlush],
  );

  const retry = useCallback(() => {
    const last = lastRequestRef.current;
    if (!last || abortRef.current) return;
    setMessages((prev) => prev.slice(0, -2)); // retire la question et la réponse en échec
    void sendMessage(last.prompt, last.societe);
  }, [sendMessage]);

  const newConversation = useCallback(() => {
    if (abortRef.current) return;
    sessionIdRef.current = null;
    lastRequestRef.current = null;
    setActiveSessionId(null);
    setMessages([]);
    setSelectedCitation(null);
    setStreamState(IDLE_STATE);
  }, []);

  const loadConversation = useCallback((sessionId: string, loaded: ChatMessage[]) => {
    if (abortRef.current) return;
    sessionIdRef.current = sessionId;
    lastRequestRef.current = null;
    setActiveSessionId(sessionId);
    setMessages(loaded);
    setSelectedCitation(null);
    setStreamState(IDLE_STATE);
  }, []);

  useEffect(
    () => () => {
      abortRef.current?.abort();
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    },
    [],
  );

  const isBusy = streamState.phase === "retrieving" || streamState.phase === "generating";

  return {
    messages,
    streamState,
    isBusy,
    activeSessionId,
    selectedCitation,
    setSelectedCitation,
    sendMessage,
    stopGeneration,
    retry,
    newConversation,
    loadConversation,
  };
}
