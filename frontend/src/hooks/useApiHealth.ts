"use client";

import { useEffect, useState } from "react";

import { HEALTH_URL } from "@/lib/config";

export type ApiStatus = "checking" | "healthy" | "degraded" | "offline";

export interface ApiHealth {
  status: ApiStatus;
  services: Record<string, boolean>;
}

/** Interroge GET /health au montage puis périodiquement : l'indicateur de l'en-tête reflète l'état réel. */
export function useApiHealth(intervalMs: number = 15_000): ApiHealth {
  const [health, setHealth] = useState<ApiHealth>({ status: "checking", services: {} });

  useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();

    const check = async () => {
      try {
        const response = await fetch(HEALTH_URL, { cache: "no-store", signal: controller.signal });
        const body: unknown = await response.json();
        if (cancelled) return;
        const record = typeof body === "object" && body !== null ? (body as Record<string, unknown>) : {};
        const services: Record<string, boolean> = {};
        if (typeof record.services === "object" && record.services !== null) {
          for (const [name, ok] of Object.entries(record.services)) services[name] = ok === true;
        }
        setHealth({ status: record.status === "healthy" ? "healthy" : "degraded", services });
      } catch {
        if (!cancelled) setHealth({ status: "offline", services: {} });
      }
    };

    void check();
    const timer = setInterval(() => void check(), intervalMs);
    return () => {
      cancelled = true;
      controller.abort();
      clearInterval(timer);
    };
  }, [intervalMs]);

  return health;
}
