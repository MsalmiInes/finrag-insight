import type { Citation } from "./types";

/** Page d'un extrait, si l'API l'a renvoyée dans metadata. */
export function citationPage(citation: Citation): string | null {
  const page = citation.metadata?.page;
  return typeof page === "number" || typeof page === "string" ? String(page) : null;
}

function baseName(path: string): string {
  return (path.split(/[\\/]/).pop() ?? path).trim().toLowerCase();
}

// Format imposé au LLM par le prompt système (rag_engine.SYSTEM_PROMPT) : « (fichier, p. N) ».
const FILE_PAGE = /\(\s*([^()]+?)\s*,\s*p\.?\s*(\d+)[^()]*\)/gi;
// Le contexte du LLM numérote ses extraits « [Extrait i | fichier | p. N] » dans le même ordre que l'événement
// « sources » : « (extrait 1) » ou « extraits 1 et 3 » désignent donc la source 1 (ou 1 et 3).
const EXTRAIT = /(extraits?\s+)(\d{1,2}(?:\s*(?:,|et|&)\s*\d{1,2})*)/gi;
// Format [1], [2] : repris tel quel, sauf s'il est déjà un lien Markdown.
const NUMBERED = /\[(\d{1,2})\](?!\()/g;

const pill = (index: number): string => `[${index + 1}](#cite-${index + 1})`;

/**
 * Remplace, dans le texte généré, les références documentaires par des liens Markdown `#cite-N`
 * que le composant de rendu transforme en pastilles cliquables.
 * - « (lvmh_2024.pdf, p. 115) » -> pastille de l'extrait dont le fichier et la page correspondent ;
 * - « (extrait 2) » ou « extraits 1 et 3 » -> pastilles des sources correspondantes ;
 * - « [2] » -> pastille de la 2e source ;
 * Une référence qui ne correspond à aucune source reçue est laissée intacte.
 */
export function linkCitations(text: string, citations: Citation[]): string {
  if (citations.length === 0 || text.length === 0) return text;

  const withFilePages = text.replace(FILE_PAGE, (match: string, file: string, page: string) => {
    const wanted = baseName(file);
    const exact = citations.findIndex((c) => baseName(c.document_id) === wanted && citationPage(c) === page);
    if (exact >= 0) return pill(exact);
    const sameFile = citations.findIndex((c) => baseName(c.document_id) === wanted);
    return sameFile >= 0 ? pill(sameFile) : match;
  });

  const withExtraits = withFilePages.replace(EXTRAIT, (match: string, prefix: string, list: string) => {
    let known = false;
    const linked = list.replace(/\d{1,2}/g, (n: string) => {
      const index = Number(n) - 1;
      if (index < 0 || index >= citations.length) return n;
      known = true;
      return pill(index);
    });
    return known ? `${prefix}${linked}` : match;
  });

  return withExtraits.replace(NUMBERED, (match: string, n: string) => {
    const index = Number(n) - 1;
    return index >= 0 && index < citations.length ? pill(index) : match;
  });
}

/** Référence copiable d'une source (bouton « Copier la référence » du tiroir). */
export function formatReference(citation: Citation): string {
  const page = citationPage(citation);
  return page
    ? `${citation.document_id}, p. ${page} (chunk ${citation.chunk_id})`
    : `${citation.document_id} (chunk ${citation.chunk_id})`;
}
