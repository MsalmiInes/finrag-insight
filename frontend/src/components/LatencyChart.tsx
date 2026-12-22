"use client";

import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatMs } from "@/lib/format";
import type { TimingsMs } from "@/lib/types";

/** Étapes du pipeline, dans l'ordre d'exécution (clés de timings_ms renvoyées par l'API). */
const STAGES: { key: string; label: string; color: string }[] = [
  { key: "encodage", label: "Encodage (bge-m3)", color: "#6366f1" },
  { key: "qdrant", label: "Qdrant (dense)", color: "#3b82f6" },
  { key: "bm25", label: "BM25", color: "#0ea5e9" },
  { key: "rrf", label: "Fusion RRF", color: "#14b8a6" },
  { key: "rerank", label: "Cross-Encoder", color: "#f59e0b" },
  { key: "generation", label: "LLM (génération)", color: "#10b981" },
];

interface LatencyChartProps {
  timings: TimingsMs;
}

/** Histogramme de la latence par étape : montre immédiatement où le temps est dépensé. */
export function LatencyChart({ timings }: LatencyChartProps) {
  const data = STAGES.filter((s) => typeof timings[s.key] === "number").map((s) => ({
    label: s.label,
    ms: Math.round(timings[s.key] ?? 0),
    color: s.color,
  }));
  if (data.length === 0) return null;

  return (
    <div className="h-44 w-full" aria-label="Latence par étape du pipeline">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 56, bottom: 4, left: 8 }}>
          <XAxis type="number" hide />
          <YAxis
            type="category"
            dataKey="label"
            width={118}
            tick={{ fontSize: 11, fill: "#475569" }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip formatter={(value) => formatMs(Number(value))} cursor={{ fill: "#f1f5f9" }} />
          <Bar
            dataKey="ms"
            radius={[0, 4, 4, 0]}
            label={{ position: "right", fontSize: 11, fill: "#475569", formatter: (v: unknown) => formatMs(Number(v)) }}
          >
            {data.map((d) => (
              <Cell key={d.label} fill={d.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
