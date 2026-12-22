"use client";

import { useMemo, useState } from "react";
import { History, ListChecks, Loader2, MessageSquarePlus, RefreshCw, Search, X } from "lucide-react";

import type { UseHistory } from "@/hooks/useHistory";
import { formatDate } from "@/lib/history";
import { QUESTION_LIBRARY } from "@/lib/questions.generated";
import type { LibraryQuestion, Societe } from "@/lib/types";

type Tab = "questions" | "history";

const GROUPS: { societe: Exclude<Societe, "all">; label: string }[] = [
  { societe: "lvmh", label: "LVMH" },
  { societe: "orange", label: "Orange" },
  { societe: "totalenergies", label: "TotalEnergies" },
];

interface SidebarProps {
  open: boolean;
  onClose: () => void;
  isBusy: boolean;
  activeSessionId: string | null;
  history: UseHistory;
  /** Session en cours de chargement (pour afficher un spinner sur la ligne cliquée). */
  loadingSessionId: string | null;
  sessionError: string | null;
  onAsk: (question: LibraryQuestion) => void;
  onOpenSession: (sessionId: string) => void;
  onNewConversation: () => void;
}

export function Sidebar({
  open,
  onClose,
  isBusy,
  activeSessionId,
  history,
  loadingSessionId,
  sessionError,
  onAsk,
  onOpenSession,
  onNewConversation,
}: SidebarProps) {
  const [tab, setTab] = useState<Tab>("questions");
  const [filter, setFilter] = useState("");

  const filtered = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    return needle ? QUESTION_LIBRARY.filter((q) => q.question.toLowerCase().includes(needle)) : QUESTION_LIBRARY;
  }, [filter]);

  const tabClass = (active: boolean) =>
    `flex flex-1 items-center justify-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-semibold transition ${
      active ? "border-blue-600 text-blue-700" : "border-transparent text-slate-500 hover:text-slate-700"
    }`;

  return (
    <aside
      aria-label="Questions et historique"
      className={`fixed inset-y-0 left-0 z-40 flex w-80 flex-col border-r border-slate-200 bg-white shadow-xl transition-transform duration-300 lg:static lg:z-auto lg:translate-x-0 lg:shadow-none ${
        open ? "translate-x-0" : "-translate-x-full"
      }`}
    >
      <div className="flex items-center gap-2 border-b border-slate-200 p-3">
        <button
          type="button"
          onClick={() => {
            onNewConversation();
            onClose();
          }}
          disabled={isBusy}
          className="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:opacity-50"
        >
          <MessageSquarePlus className="h-4 w-4" />
          Nouvelle conversation
        </button>
        <button
          type="button"
          onClick={onClose}
          aria-label="Fermer le panneau"
          className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-slate-600 lg:hidden"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="flex border-b border-slate-200" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "questions"}
          onClick={() => setTab("questions")}
          className={tabClass(tab === "questions")}
        >
          <ListChecks className="h-4 w-4" />
          Questions
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "history"}
          onClick={() => setTab("history")}
          className={tabClass(tab === "history")}
        >
          <History className="h-4 w-4" />
          Historique
          {history.sessions.length > 0 && (
            <span className="rounded-full bg-slate-100 px-1.5 text-[10px] font-bold text-slate-600">
              {history.sessions.length}
            </span>
          )}
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-3">
        {tab === "questions" && (
          <div className="space-y-3">
            <label className="relative block">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="search"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                placeholder="Filtrer les questions…"
                aria-label="Filtrer les questions"
                className="w-full rounded-lg border border-slate-300 py-2 pl-8 pr-3 text-xs focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100"
              />
            </label>

            {GROUPS.map((group) => {
              const questions = filtered.filter((q) => q.societe === group.societe);
              const total = QUESTION_LIBRARY.filter((q) => q.societe === group.societe).length;
              if (total === 0) return null;
              return (
                <details key={group.societe} open={group.societe === "lvmh" || filter.trim() !== ""} className="group">
                  <summary className="flex cursor-pointer select-none items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs font-bold uppercase tracking-wider text-slate-600 hover:bg-slate-100">
                    {group.label}
                    <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-500">
                      {questions.length}/{total}
                    </span>
                  </summary>
                  <ul className="mt-2 space-y-1.5">
                    {questions.map((q) => (
                      <li key={q.id}>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => {
                            onAsk(q);
                            onClose();
                          }}
                          title={q.expected ? `Réponse attendue : ${q.expected}` : undefined}
                          className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-left transition hover:border-blue-300 hover:bg-blue-50 disabled:opacity-50"
                        >
                          <span className="text-[10px] font-bold text-blue-600">{q.id}</span>
                          <span className="line-clamp-3 block text-xs leading-snug text-slate-700">{q.question}</span>
                        </button>
                      </li>
                    ))}
                    {questions.length === 0 && <li className="px-1 text-xs text-slate-400">Aucune question ne correspond.</li>}
                  </ul>
                </details>
              );
            })}
            <p className="px-1 text-[11px] leading-snug text-slate-400">
              Questions du jeu de référence, avec leur formulation exacte. Survoler une question affiche la réponse attendue.
            </p>
          </div>
        )}

        {tab === "history" && (
          <div className="space-y-2">
            <div className="flex items-center justify-between px-1">
              <span className="text-xs font-semibold text-slate-500">
                {history.sessions.length} conversation{history.sessions.length > 1 ? "s" : ""}
              </span>
              <button
                type="button"
                onClick={() => void history.refresh()}
                aria-label="Rafraîchir l'historique"
                className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
              >
                <RefreshCw className="h-4 w-4" />
              </button>
            </div>

            {history.status === "loading" && (
              <div className="flex items-center gap-2 px-1 py-4 text-xs text-slate-500" role="status">
                <Loader2 className="h-4 w-4 animate-spin" />
                Chargement de l&apos;historique…
              </div>
            )}

            {history.status === "error" && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800" role="alert">
                <p>Historique indisponible : {history.error}</p>
                <button type="button" onClick={() => void history.refresh()} className="mt-2 font-semibold underline">
                  Réessayer
                </button>
              </div>
            )}

            {sessionError && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800" role="alert">
                {sessionError}
              </div>
            )}

            {history.status === "ready" && history.sessions.length === 0 && (
              <p className="px-1 py-4 text-xs leading-relaxed text-slate-500">
                Aucune conversation enregistrée. Pose une question : elle apparaîtra ici une fois la réponse terminée.
              </p>
            )}

            <ul className="space-y-1.5">
              {history.sessions.map((s) => {
                const active = s.sessionId === activeSessionId;
                return (
                  <li key={s.sessionId}>
                    <button
                      type="button"
                      disabled={isBusy || loadingSessionId !== null}
                      onClick={() => {
                        onOpenSession(s.sessionId);
                        onClose();
                      }}
                      aria-current={active ? "true" : undefined}
                      className={`w-full rounded-lg border px-3 py-2 text-left transition disabled:opacity-60 ${
                        active ? "border-blue-400 bg-blue-50" : "border-slate-200 bg-white hover:border-blue-300 hover:bg-blue-50"
                      }`}
                    >
                      <span className="line-clamp-2 block text-xs font-medium leading-snug text-slate-800">{s.title}</span>
                      <span className="mt-1 flex items-center gap-2 text-[10px] text-slate-400">
                        {loadingSessionId === s.sessionId && <Loader2 className="h-3 w-3 animate-spin" />}
                        {formatDate(s.lastAt)} · {s.exchanges} question{s.exchanges > 1 ? "s" : ""}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>

            {history.hasMore && (
              <button
                type="button"
                onClick={() => void history.loadMore()}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
              >
                Charger les messages plus anciens
              </button>
            )}

            <p className="px-1 pt-2 text-[11px] leading-snug text-slate-400">
              Lu dans PostgreSQL (GET /api/v1/history). Ouvrir une conversation permet d&apos;y ajouter de nouvelles questions.
            </p>
          </div>
        )}
      </div>
    </aside>
  );
}
