"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { Menu, Send, Sparkles, Square } from "lucide-react";

import { useApiHealth } from "@/hooks/useApiHealth";
import { useChatStream } from "@/hooks/useChatStream";
import { useHistory } from "@/hooks/useHistory";
import { fetchSessionMessages } from "@/lib/history";
import { PROMPT_MAX_LENGTH, PROMPT_MIN_LENGTH } from "@/lib/config";
import { averageScore } from "@/lib/confidence";
import { SUGGESTIONS } from "@/lib/suggestions";
import type { Citation, LibraryQuestion, Societe } from "@/lib/types";
import { AnalyticsDashboard } from "./AnalyticsDashboard";
import { MessageBubble } from "./MessageBubble";
import { Sidebar } from "./Sidebar";
import { SourceDrawer } from "./SourceDrawer";

const SOCIETES: { value: Societe; label: string }[] = [
  { value: "all", label: "Toutes les sociétés" },
  { value: "lvmh", label: "LVMH" },
  { value: "orange", label: "Orange" },
  { value: "totalenergies", label: "TotalEnergies" },
];

const HEALTH_STYLE = {
  checking: { dot: "bg-slate-400", label: "Vérification de l'API..." },
  healthy: { dot: "bg-emerald-500", label: "API prête" },
  degraded: { dot: "bg-amber-500", label: "API dégradée" },
  offline: { dot: "bg-rose-500", label: "API hors ligne" },
} as const;

export function ChatWindow() {
  const [input, setInput] = useState("");
  const [societe, setSociete] = useState<Societe>("all");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [loadingSessionId, setLoadingSessionId] = useState<string | null>(null);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const {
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
  } = useChatStream();
  const health = useApiHealth();
  const history = useHistory();
  const refreshHistory = history.refresh;

  // La réponse est enregistrée en base juste avant l'événement « done » : on rafraîchit la liste à ce moment-là.
  useEffect(() => {
    if (streamState.phase === "done") void refreshHistory();
  }, [streamState.phase, refreshHistory]);

  const scrollRef = useRef<HTMLElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);

  // Suit le flux seulement si l'utilisateur est déjà en bas : ne l'arrache pas d'une lecture en cours.
  const onScroll = useCallback(() => {
    const el = scrollRef.current;
    if (el) stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
  }, []);

  useEffect(() => {
    if (stickToBottom.current) bottomRef.current?.scrollIntoView({ behavior: "auto", block: "end" });
  }, [messages, streamState.phase]);

  const closeDrawer = useCallback(() => setSelectedCitation(null), [setSelectedCitation]);
  const openCitation = useCallback((citation: Citation) => setSelectedCitation(citation), [setSelectedCitation]);

  const submit = useCallback(
    (prompt: string, target: Societe) => {
      if (prompt.trim().length < PROMPT_MIN_LENGTH || isBusy) return;
      stickToBottom.current = true;
      setInput("");
      void sendMessage(prompt, target);
    },
    [isBusy, sendMessage],
  );

  const openSession = useCallback(
    async (sessionId: string) => {
      if (isBusy) return;
      setSessionError(null);
      setLoadingSessionId(sessionId);
      try {
        const loaded = await fetchSessionMessages(sessionId);
        stickToBottom.current = true;
        loadConversation(sessionId, loaded);
        setSociete("all");
      } catch (err: unknown) {
        setSessionError(
          err instanceof Error ? `Impossible d'ouvrir la conversation : ${err.message}` : "Impossible d'ouvrir la conversation.",
        );
      } finally {
        setLoadingSessionId(null);
      }
    },
    [isBusy, loadConversation],
  );

  const askLibraryQuestion = useCallback(
    (q: LibraryQuestion) => {
      setSociete(q.societe);
      submit(q.question, q.societe);
    },
    [submit],
  );

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    submit(input, societe);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit(input, societe);
    }
  };

  const lastMessage = messages[messages.length - 1];
  const lastWithMetrics = useMemo(
    () => [...messages].reverse().find((m) => m.role === "assistant" && m.metrics !== undefined && !m.replayed),
    [messages],
  );
  const healthView = HEALTH_STYLE[health.status];
  const servicesTitle = Object.entries(health.services)
    .map(([name, ok]) => `${name} : ${ok ? "ok" : "indisponible"}`)
    .join(" · ");

  return (
    <div className="flex h-screen flex-col bg-slate-50 text-slate-900">
      <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 shadow-sm sm:px-8">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Ouvrir les questions et l'historique"
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-white shadow">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-bold text-slate-900">FinRAG-Insight</h1>
            <p className="text-xs font-medium text-slate-500">
              Recherche hybride (dense + BM25) · Reranker Cross-Encoder · Citations
            </p>
          </div>
        </div>
        <div
          title={servicesTitle || undefined}
          className="flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-semibold text-slate-600"
        >
          <span className={`h-2 w-2 rounded-full ${healthView.dot} ${health.status === "healthy" ? "animate-pulse" : ""}`} />
          {healthView.label}
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        {sidebarOpen && (
          <div className="fixed inset-0 z-30 bg-slate-900/30 lg:hidden" onClick={() => setSidebarOpen(false)} aria-hidden />
        )}
        <Sidebar
          open={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
          isBusy={isBusy}
          activeSessionId={activeSessionId}
          history={history}
          loadingSessionId={loadingSessionId}
          sessionError={sessionError}
          onAsk={askLibraryQuestion}
          onOpenSession={openSession}
          onNewConversation={newConversation}
        />

        <div className="flex min-w-0 flex-1 flex-col">
          <main ref={scrollRef} onScroll={onScroll} className="flex-1 overflow-y-auto px-4 py-8">
            <div className="mx-auto max-w-4xl space-y-6">
              {messages.length === 0 && (
                <div className="my-10 flex flex-col items-center text-center">
                  <div className="rounded-2xl bg-blue-50 p-6 shadow-inner">
                    <Sparkles className="mx-auto mb-2 h-10 w-10 text-blue-600" />
                    <h2 className="text-lg font-bold text-slate-900">Interrogez les documents d&apos;enregistrement 2024</h2>
                    <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-slate-500">
                      LVMH, Orange et TotalEnergies. Chaque réponse cite ses sources : clique sur une pastille pour inspecter
                      l&apos;extrait.
                    </p>
                  </div>
                  <div className="mt-6 grid w-full max-w-2xl gap-2">
                    {SUGGESTIONS.map((s) => (
                      <button
                        key={s.label}
                        type="button"
                        disabled={isBusy}
                        onClick={() => {
                          setSociete(s.societe);
                          submit(s.prompt, s.societe);
                        }}
                        className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-left text-sm text-slate-700 shadow-sm transition hover:border-blue-300 hover:bg-blue-50 disabled:opacity-50"
                      >
                        <span className="block text-[11px] font-semibold uppercase tracking-wider text-blue-600">{s.label}</span>
                        {s.prompt}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {messages.map((message) => {
                const isActive = isBusy && message.id === lastMessage?.id && message.role === "assistant";
                const showAnalytics = lastWithMetrics?.id === message.id && message.metrics !== undefined;
                return (
                  <div key={message.id} className="space-y-4">
                    <MessageBubble
                      message={message}
                      isActive={isActive}
                      statusMessage={isActive ? streamState.message : ""}
                      onCite={openCitation}
                      onRetry={retry}
                    />
                    {showAnalytics && message.metrics && (
                      <AnalyticsDashboard
                        ttftMs={message.metrics.ttftMs}
                        llmTtftMs={message.metrics.llmTtftMs}
                        totalLatencyMs={message.metrics.totalLatencyMs}
                        serverLatencyMs={message.metrics.serverLatencyMs}
                        tokenCount={message.metrics.tokenCount}
                        generationMs={message.metrics.generationMs}
                        averageConfidence={averageScore(message.citations.map((c) => c.score))}
                        timings={message.metrics.serverTimings}
                      />
                    )}
                  </div>
                );
              })}

              <div ref={bottomRef} />
            </div>
          </main>

          <footer className="shrink-0 border-t border-slate-200 bg-white p-4">
            <form onSubmit={onSubmit} className="mx-auto flex max-w-4xl flex-col gap-2 sm:flex-row sm:items-end">
              <select
                value={societe}
                onChange={(e) => setSociete(e.target.value as Societe)}
                disabled={isBusy}
                aria-label="Filtrer par société"
                className="rounded-xl border border-slate-300 bg-white px-3 py-3 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
              >
                {SOCIETES.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>

              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={onKeyDown}
                disabled={isBusy}
                rows={2}
                maxLength={PROMPT_MAX_LENGTH}
                placeholder="Posez votre question sur les documents… (Entrée pour envoyer, Maj+Entrée pour un retour à la ligne)"
                className="flex-1 resize-none rounded-xl border border-slate-300 px-4 py-3 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100"
              />

              {isBusy ? (
                <button
                  type="button"
                  onClick={stopGeneration}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-rose-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-rose-700 focus:outline-none focus:ring-2 focus:ring-rose-400"
                >
                  <Square className="h-4 w-4 fill-white" />
                  Stop
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={input.trim().length < PROMPT_MIN_LENGTH}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:opacity-50"
                >
                  <Send className="h-4 w-4" />
                  Envoyer
                </button>
              )}
            </form>
          </footer>
        </div>
      </div>

      <SourceDrawer citation={selectedCitation} onClose={closeDrawer} />
    </div>
  );
}
