"use client";

import { useEffect, useRef, useState } from "react";
import { Check, Copy, FileText, X } from "lucide-react";

import { citationPage, formatReference } from "@/lib/citations";
import { confidenceLevel } from "@/lib/confidence";
import type { Citation } from "@/lib/types";

interface SourceDrawerProps {
  citation: Citation | null;
  onClose: () => void;
}

const META_LABELS: Record<string, string> = { societe: "Société", content_type: "Type de contenu" };

/** Volet coulissant d'inspection d'une source : fichier, page, score Cross-Encoder et extrait indexé. */
export function SourceDrawer({ citation, onClose }: SourceDrawerProps) {
  const open = citation !== null;
  // On garde la dernière source affichée pour que le contenu ne disparaisse pas pendant l'animation de fermeture.
  const lastCitation = useRef<Citation | null>(null);
  if (citation) lastCitation.current = citation;
  const shown = citation ?? lastCitation.current;

  const [copied, setCopied] = useState(false);
  const closeButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    setCopied(false);
    closeButton.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, citation, onClose]);

  const copyReference = async () => {
    if (!shown) return;
    try {
      await navigator.clipboard.writeText(formatReference(shown));
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false); // presse-papiers indisponible (contexte non sécurisé) : on n'affiche pas de faux succès
    }
  };

  const level = shown ? confidenceLevel(shown.score) : null;
  const page = shown ? citationPage(shown) : null;
  const percent = shown ? Math.round(shown.score * 100) : 0;
  const extraMeta = shown
    ? Object.entries(shown.metadata ?? {}).filter(([key, value]) => key !== "page" && typeof value === "string")
    : [];

  return (
    <div
      className={`fixed inset-0 z-50 transition-opacity duration-300 ${open ? "opacity-100" : "pointer-events-none opacity-0"}`}
      aria-hidden={!open}
    >
      <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-sm" onClick={onClose} />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Preuve documentaire"
        className={`absolute inset-y-0 right-0 w-full max-w-md bg-white shadow-2xl transition-transform duration-300 ease-in-out ${
          open ? "translate-x-0" : "translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-6 py-4">
          <div className="flex items-center gap-2">
            <FileText className="h-5 w-5 text-blue-600" />
            <h2 className="text-base font-semibold text-slate-900">Preuve documentaire</h2>
          </div>
          <button
            ref={closeButton}
            type="button"
            onClick={onClose}
            aria-label="Fermer"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-200 hover:text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-300"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {shown && level && (
          <div className="h-[calc(100vh-65px)] space-y-6 overflow-y-auto p-6">
            <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-slate-500">Pertinence Cross-Encoder</span>
                <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${level.badge}`}>
                  {percent}% · {level.label}
                </span>
              </div>
              <div
                className="h-2 overflow-hidden rounded-full bg-slate-100"
                role="meter"
                aria-valuenow={percent}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div className={`h-full rounded-full ${level.bar}`} style={{ width: `${percent}%` }} />
              </div>

              <div>
                <p className="text-xs font-medium text-slate-500">Document source :</p>
                <p className="break-all text-sm font-semibold text-slate-800">{shown.document_id}</p>
              </div>

              <div className="grid grid-cols-2 gap-2 border-t border-slate-100 pt-3 text-xs text-slate-600">
                {page && (
                  <div>
                    <span className="text-slate-400">Page : </span>
                    <span className="font-semibold text-slate-700">{page}</span>
                  </div>
                )}
                {extraMeta.map(([key, value]) => (
                  <div key={key}>
                    <span className="text-slate-400">{META_LABELS[key] ?? key} : </span>
                    <span className="font-semibold text-slate-700">{String(value)}</span>
                  </div>
                ))}
                <div className="col-span-2">
                  <span className="text-slate-400">Chunk : </span>
                  <span className="break-all font-mono text-slate-700">{shown.chunk_id}</span>
                </div>
              </div>
            </div>

            <div className="space-y-2">
              <h3 className="text-xs font-medium uppercase tracking-wider text-slate-500">Extrait indexé dans Qdrant</h3>
              <div className="select-text whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-4 font-mono text-xs leading-relaxed text-slate-800">
                {shown.content_snippet}
                {shown.content_snippet.length >= 500 ? "…" : ""}
              </div>
              <p className="text-[11px] text-slate-400">L&apos;API renvoie les 500 premiers caractères du chunk.</p>
            </div>

            <button
              type="button"
              onClick={copyReference}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm transition hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
            >
              {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
              {copied ? "Référence copiée" : "Copier la référence"}
            </button>
          </div>
        )}
      </aside>
    </div>
  );
}
