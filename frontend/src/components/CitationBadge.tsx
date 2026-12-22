import { citationPage } from "@/lib/citations";
import { confidenceLevel } from "@/lib/confidence";
import type { Citation } from "@/lib/types";

interface CitationBadgeProps {
  index: number;
  citation: Citation;
  onSelect: (citation: Citation) => void;
}

/** Pastille de la barre « Sources citées » : numéro, fichier, page et score. */
export function CitationBadge({ index, citation, onSelect }: CitationBadgeProps) {
  const level = confidenceLevel(citation.score);
  const page = citationPage(citation);
  return (
    <button
      type="button"
      onClick={() => onSelect(citation)}
      title={`Inspecter la source ${index + 1} : ${citation.document_id}${page ? `, p. ${page}` : ""}`}
      className="inline-flex items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 shadow-sm transition hover:bg-blue-100 focus:outline-none focus:ring-2 focus:ring-blue-300"
    >
      <span className="font-bold">[{index + 1}]</span>
      <span className="max-w-[130px] truncate">{citation.document_id}</span>
      {page && <span className="text-[10px] opacity-75">p.{page}</span>}
      <span className={`rounded border px-1 font-mono text-[10px] ${level.badge}`}>{Math.round(citation.score * 100)}%</span>
    </button>
  );
}
