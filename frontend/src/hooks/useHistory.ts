"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { HISTORY_PAGE_SIZE, fetchHistoryPage, groupSessions } from "@/lib/history";
import type { HistoryItem, SessionSummary } from "@/lib/types";

export type HistoryStatus = "loading" | "ready" | "error";

export interface UseHistory {
  sessions: SessionSummary[];
  status: HistoryStatus;
  error: string;
  hasMore: boolean;
  /** Recharge depuis le début (appelé après chaque réponse terminée). */
  refresh: () => Promise<void>;
  loadMore: () => Promise<void>;
}

/** Liste des conversations, lue dans PostgreSQL via GET /api/v1/history. */
export function useHistory(): UseHistory {
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState<HistoryStatus>("loading");
  const [error, setError] = useState("");
  const controllerRef = useRef<AbortController | null>(null);

  const run = useCallback(async (append: boolean, offset: number) => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    if (!append) setStatus((prev) => (prev === "ready" ? prev : "loading")); // pas de clignotement lors d'un rafraîchissement
    try {
      const page = await fetchHistoryPage({ limit: HISTORY_PAGE_SIZE, offset, signal: controller.signal });
      if (controller.signal.aborted) return;
      setTotal(page.total);
      setItems((prev) => {
        if (!append) return page.items;
        const known = new Set(prev.map((i) => i.id));
        return [...prev, ...page.items.filter((i) => !known.has(i.id))];
      });
      setError("");
      setStatus("ready");
    } catch (err: unknown) {
      if (controller.signal.aborted) return;
      setError(err instanceof TypeError ? "API injoignable." : err instanceof Error ? err.message : "Erreur inconnue.");
      setStatus("error");
    }
  }, []);

  const refresh = useCallback(() => run(false, 0), [run]);
  const loadMore = useCallback(() => run(true, items.length), [run, items.length]);

  useEffect(() => {
    void run(false, 0);
    return () => controllerRef.current?.abort();
  }, [run]);

  const sessions = useMemo(() => groupSessions(items), [items]);
  return { sessions, status, error, hasMore: items.length < total, refresh, loadMore };
}
