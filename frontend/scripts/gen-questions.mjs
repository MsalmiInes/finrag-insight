// Génère src/lib/questions.generated.ts depuis le jeu de référence du projet (data/benchmark_golden.json).
// Les questions gardent EXACTEMENT la formulation validée : le LLM est sensible à la reformulation.
//   npm run questions                       (lit ../data/benchmark_golden.json)
//   node scripts/gen-questions.mjs <fichier.json>
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const source = path.resolve(process.argv[2] ?? path.join(here, "../../data/benchmark_golden.json"));
const target = path.join(here, "../src/lib/questions.generated.ts");
const SOCIETES = new Set(["lvmh", "orange", "totalenergies"]);

if (!fs.existsSync(source)) {
  console.error(`Fichier introuvable : ${source}\nLancer la commande depuis frontend/ dans le dépôt du projet.`);
  process.exit(1);
}

const raw = JSON.parse(fs.readFileSync(source, "utf8"));
if (!Array.isArray(raw)) {
  console.error("Le jeu de référence doit être un tableau JSON.");
  process.exit(1);
}

const rows = [];
for (const q of raw) {
  const societe = String(q.societe ?? "").toLowerCase();
  if (typeof q.question !== "string" || !SOCIETES.has(societe)) {
    console.warn(`Ignorée (société ou question invalide) : ${q.id ?? "?"}`);
    continue;
  }
  rows.push({ id: String(q.id ?? "?"), societe, question: q.question.trim(), expected: String(q.ground_truth ?? "").trim() });
}
const num = (id) => Number.parseInt(id.replace(/\D/g, ""), 10) || 0;
rows.sort((a, b) => num(a.id) - num(b.id));

const body = rows.map((r) => `  ${JSON.stringify(r)},`).join("\n");
fs.writeFileSync(
  target,
  `// AUTO-GÉNÉRÉ par scripts/gen-questions.mjs depuis data/benchmark_golden.json : ne pas modifier à la main.\n` +
    `// Régénérer avec : npm run questions\n` +
    `import type { LibraryQuestion } from "./types";\n\n` +
    `export const QUESTION_LIBRARY: LibraryQuestion[] = [\n${body}\n];\n`,
);
const count = (s) => rows.filter((r) => r.societe === s).length;
console.log(
  `${rows.length} questions écrites (LVMH ${count("lvmh")}, Orange ${count("orange")}, TotalEnergies ${count("totalenergies")}) -> ${path.relative(process.cwd(), target)}`,
);
