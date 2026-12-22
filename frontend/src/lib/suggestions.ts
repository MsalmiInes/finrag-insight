import type { Societe } from "./types";

export interface Suggestion {
  label: string;
  societe: Societe;
  prompt: string;
}

/** Questions du jeu de référence, formulées exactement comme dans data/benchmark_golden.json
 *  (le LLM est sensible à la formulation : ne pas les reformuler). */
export const SUGGESTIONS: Suggestion[] = [
  {
    label: "LVMH · émissions de GES (scope 3)",
    societe: "lvmh",
    prompt: "Quelle part des émissions de GES du scope 3 de LVMH en 2024 provient du groupe d'activités Mode et Maroquinerie ?",
  },
  {
    label: "TotalEnergies · capital social",
    societe: "totalenergies",
    prompt: "Quel est le capital social de TotalEnergies SE au 31 décembre 2024 ?",
  },
  {
    label: "Orange · Services Financiers Mobiles",
    societe: "orange",
    prompt: "Quel montant de dépréciation avait été constaté sur Services Financiers Mobiles en 2022 chez Orange ?",
  },
];
