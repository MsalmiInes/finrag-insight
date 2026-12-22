/** Seuils de confiance (slide 7 du cours). À recalibrer si les scores réels de ton reranker diffèrent. */
export const CONFIDENCE_HIGH = 0.85;
export const CONFIDENCE_MEDIUM = 0.7;

export type ConfidenceKey = "high" | "medium" | "low";

export interface ConfidenceLevel {
  key: ConfidenceKey;
  label: string;
  /** Classes Tailwind du badge (texte, fond, bordure). */
  badge: string;
  /** Classe Tailwind de la barre de jauge. */
  bar: string;
}

export function confidenceLevel(score: number): ConfidenceLevel {
  if (score >= CONFIDENCE_HIGH) {
    return { key: "high", label: "Élevée", badge: "bg-emerald-100 text-emerald-800 border-emerald-300", bar: "bg-emerald-500" };
  }
  if (score >= CONFIDENCE_MEDIUM) {
    return { key: "medium", label: "Moyenne", badge: "bg-amber-100 text-amber-800 border-amber-300", bar: "bg-amber-500" };
  }
  return { key: "low", label: "Faible", badge: "bg-rose-100 text-rose-800 border-rose-300", bar: "bg-rose-500" };
}

export function averageScore(scores: number[]): number {
  if (scores.length === 0) return 0;
  return scores.reduce((sum, s) => sum + s, 0) / scores.length;
}
