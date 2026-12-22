import { Activity, AlertTriangle, Clock, Database, Gauge, Zap } from "lucide-react";
import type { ReactNode } from "react";

import { confidenceLevel } from "@/lib/confidence";
import type { TimingsMs } from "@/lib/types";
import { formatMs } from "@/lib/format";
import { LatencyChart } from "./LatencyChart";

interface AnalyticsDashboardProps {
  /** TTFT perçu : soumission -> premier token (recherche + reranking inclus). */
  ttftMs?: number;
  /** TTFT du LLM seul. */
  llmTtftMs?: number;
  /** Soumission -> fin du flux, mesuré dans le navigateur. */
  totalLatencyMs?: number;
  /** Durée mesurée par le serveur, affichée en indication. */
  serverLatencyMs?: number;
  tokenCount: number;
  generationMs?: number;
  /** Moyenne des scores Cross-Encoder des sources retenues, entre 0 et 1. */
  averageConfidence: number;
  timings?: TimingsMs;
}

interface KpiProps {
  icon: ReactNode;
  tone: string;
  label: string;
  value: string;
  hint?: string;
}

function Kpi({ icon, tone, label, value, hint }: KpiProps) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-slate-100 bg-slate-50 p-3">
      <div className={`rounded-lg p-2.5 ${tone}`}>{icon}</div>
      <div className="min-w-0">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</p>
        <p className="font-mono text-lg font-bold text-slate-900">{value}</p>
        {hint && <p className="text-[10px] leading-tight text-slate-400">{hint}</p>}
      </div>
    </div>
  );
}

/** Bandeau télémétrique de la dernière réponse : KPIs de serving + latence par étape + alerte de confiance. */
export function AnalyticsDashboard({
  ttftMs,
  llmTtftMs,
  totalLatencyMs,
  serverLatencyMs,
  tokenCount,
  generationMs,
  averageConfidence,
  timings,
}: AnalyticsDashboardProps) {
  const tokensPerSecond =
    generationMs !== undefined && generationMs > 0 && tokenCount > 0
      ? Math.round((tokenCount / (generationMs / 1000)) * 10) / 10
      : 0;
  const level = confidenceLevel(averageConfidence);
  const percent = Math.round(averageConfidence * 100);

  return (
    <section
      aria-label="Télémétrie de la dernière réponse"
      className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
    >
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Kpi
          icon={<Clock className="h-5 w-5" />}
          tone="bg-blue-100 text-blue-700"
          label="TTFT perçu"
          value={ttftMs !== undefined ? formatMs(ttftMs) : "—"}
          hint="inclut recherche + reranking"
        />
        <Kpi
          icon={<Zap className="h-5 w-5" />}
          tone="bg-violet-100 text-violet-700"
          label="TTFT du LLM"
          value={llmTtftMs !== undefined ? formatMs(llmTtftMs) : "—"}
          hint="génération seule"
        />
        <Kpi
          icon={<Activity className="h-5 w-5" />}
          tone="bg-indigo-100 text-indigo-700"
          label="Latence totale"
          value={totalLatencyMs !== undefined ? formatMs(totalLatencyMs) : "—"}
          hint={serverLatencyMs !== undefined ? `dont ${formatMs(serverLatencyMs)} côté serveur` : undefined}
        />
        <Kpi
          icon={<Gauge className="h-5 w-5" />}
          tone="bg-emerald-100 text-emerald-700"
          label="Débit"
          value={tokensPerSecond > 0 ? `${tokensPerSecond} tok/s` : "—"}
          hint={`${tokenCount} paquets reçus`}
        />
        <div className="flex items-center gap-3 rounded-xl border border-slate-100 bg-slate-50 p-3">
          <div className="rounded-lg bg-amber-100 p-2.5 text-amber-700">
            <Database className="h-5 w-5" />
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Confiance RAG</p>
            <div className="mt-0.5 flex items-center gap-1.5">
              <span className="font-mono text-lg font-bold text-slate-900">{percent}%</span>
              <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${level.badge}`}>{level.label}</span>
            </div>
            <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-200">
              <div className={`h-full rounded-full ${level.bar}`} style={{ width: `${percent}%` }} />
            </div>
          </div>
        </div>
      </div>

      {level.key === "low" && (
        <div
          className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
          role="alert"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            Confiance documentaire faible : la réponse peut s&apos;appuyer sur des extraits peu pertinents. Vérifier les sources.
          </span>
        </div>
      )}

      {timings && <LatencyChart timings={timings} />}
    </section>
  );
}
