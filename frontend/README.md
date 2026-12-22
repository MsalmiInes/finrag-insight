# FinRAG-Insight : frontend (séance 5)

Interface web de chat en streaming connectée à l'API FastAPI de la séance 4 : réponse token par token, bouton Stop,
citations cliquables avec tiroir d'inspection des extraits, bandeau de télémétrie (TTFT, latence, confiance),
bibliothèque de questions du jeu de référence et historique des conversations lu dans PostgreSQL.

Stack : Next.js 14 (App Router), React 18, TypeScript strict, Tailwind CSS 3, `@microsoft/fetch-event-source`,
`react-markdown`, `recharts`.

## Lancer

Prérequis : Node.js 18.18+ et l'API de la séance 4 démarrée (voir `docs/API_SEANCE4.md`).

```bash
# Terminal A : backend (venv activé, sans --reload). Attendre « Moteur RAG prêt (6143 chunks) ».
source .venv/bin/activate && uvicorn app.main:app --port 8000

# Terminal B : frontend
cd frontend
cp .env.local.example .env.local      # une seule fois
npm install
npm run dev                            # http://localhost:3000
```

Ouvrir **http://localhost:3000** (et non 127.0.0.1) : le CORS du backend n'autorise que cette origine par défaut
(variable `CORS_ORIGINS`).

Vérifications : `npm run typecheck` (TypeScript strict, 0 erreur) et `npm run build`.

### Bibliothèque de questions

Le panneau de gauche (onglet **Questions**) propose les questions du jeu de référence, groupées par société, avec filtre
texte. Un clic envoie la question **telle quelle** (le LLM est sensible à la formulation) avec le bon filtre de société ;
survoler une question affiche la réponse attendue pour contrôler le résultat.

La liste est générée depuis `data/benchmark_golden.json` : après toute modification du jeu de référence, relancer

```bash
npm run questions      # depuis frontend/ ; écrit src/lib/questions.generated.ts
```

### Historique

L'onglet **Historique** liste les conversations (messages regroupés par `session_id`) lues via `GET /api/v1/history`.
Ouvrir une conversation recharge ses questions, réponses et sources (lecture seule, mesures détaillées non conservées en
base) ; une nouvelle question posée ensuite s'ajoute à la même conversation dans PostgreSQL. La liste se rafraîchit
après chaque réponse terminée. « Nouvelle conversation » repart sur un nouveau `session_id`.

### Développer sans le backend

`npm run mock` lance un serveur SSE **simulé** (texte et extraits factices, préfixés `[MOCK]`) sur le port 8000 :
utile pour travailler l'interface sans attendre 30 s par requête. Ne pas le présenter comme une vraie réponse.
Arrêter uvicorn avant, ou `MOCK_PORT=8001 npm run mock` avec `NEXT_PUBLIC_API_URL=http://localhost:8001`.
Questions spéciales du mock : un prompt contenant `boom` déclenche un événement `error`.

## Contrat avec l'API

`POST {NEXT_PUBLIC_API_URL}/api/v1/chat/stream`, corps :

```json
{ "prompt": "…", "session_id": "web-<uuid>", "top_k": 5, "filters": { "societe": "lvmh" } }
```

Flux SSE : un JSON par événement, discriminé par `type` (`src/lib/types.ts`, validé dans `src/lib/sse.ts`).

| `type` | Champs utilisés | Effet dans l'interface |
|---|---|---|
| `status` | `step`, `message` | Spinner + message + chronomètre pendant la recherche |
| `sources` | `citations[]` (`chunk_id`, `document_id`, `score`, `content_snippet`, `metadata.page`) | Barre « Sources citées » |
| `token` | `content` | Ajout au texte (via tampon) |
| `done` | `total_latency_ms`, `timings_ms` | Fin du curseur, KPIs et histogramme |
| `error` | `message` | Bandeau d'erreur + bouton Réessayer |

Erreurs HTTP (ex. 422 `validation_error`) : lues et affichées en clair (`describeHttpError`).

## Architecture

```
src/
  app/            layout.tsx, page.tsx, globals.css
  hooks/
    useChatStream.ts   SSE, AbortController, tampon de tokens, métriques, erreurs
    useApiHealth.ts    GET /health périodique -> pastille de l'en-tête
    useHistory.ts      liste des conversations (GET /api/v1/history, pagination)
  components/
    ChatWindow.tsx          orchestration, saisie, filtre société, Stop
    Sidebar.tsx             onglets Questions (bibliothèque) et Historique (conversations)
    MessageBubble.tsx       bulle (memo) : Markdown, curseur, pastilles, télémétrie
    CitationBadge.tsx       pastille de la barre de sources
    SourceDrawer.tsx        volet coulissant : fichier, page, score, extrait, copie
    AnalyticsDashboard.tsx  KPIs + alerte de confiance faible
    LatencyChart.tsx        histogramme de latence par étape (recharts)
  lib/            types, parsing SSE, citations, historique, seuils de confiance, config, questions
  scripts/        gen-questions.mjs : génère la bibliothèque depuis data/benchmark_golden.json
```

La logique réseau est isolée dans le hook ; les composants ne reçoivent que des données et des callbacks.

## Choix techniques (pour le Q&A)

- **`fetch-event-source` et non `EventSource`** : `EventSource` ne sait faire que du GET sans en-têtes. Notre requête est un POST JSON.
- **Pas de rendu par token** : les tokens arrivent à 30-60/s. Ils sont accumulés dans un `useRef` et vidés au plus une fois par image
  d'écran (`requestAnimationFrame`) : au plus ~60 rendus/s quel que soit le débit, et un seul message est modifié.
  `MessageBubble` est enveloppé dans `React.memo` : les messages précédents ne sont pas re-rendus.
- **Stop** : `AbortController.abort()` ferme la connexion HTTP. Le tampon est vidé pour garder le texte déjà reçu, le message
  passe en « interrompu ». Côté serveur, la déconnexion annule le flux de réponse.
- **`openWhenHidden: true`** : sinon la bibliothèque coupe puis relance la requête quand l'onglet est masqué, ce qui renverrait la
  question (≈ 30 s de calcul) à chaque changement d'onglet.
- **Pas de reconnexion automatique** (`onerror` relance l'erreur, `onclose` lève si le flux s'est fermé sans `done`) : relancer une
  requête RAG est coûteux et dupliquerait l'échange. L'utilisateur choisit « Réessayer ».
- **Typage** : `strict`, union discriminée `SseEvent`, aucun `any`. Le JSON reçu est validé avant usage (`parseSseEvent`).
- **Pastilles dans le texte** : le prompt système impose au LLM la forme `(fichier, p. N)`. `linkCitations` la remplace par une pastille
  `[k]` quand le fichier et la page correspondent à une source reçue (les `[k]` sont aussi reconnus). Une référence sans source
  correspondante reste en texte brut : on ne fabrique jamais de lien.
- **Deux TTFT** : le TTFT *perçu* (soumission -> premier token, qui inclut recherche hybride + reranking CPU) est de l'ordre de
  25 à 45 s. Le TTFT *du LLM* (`timings_ms.ttft`) est d'environ 0,8 s. Les deux sont affichés pour ne pas confondre.
  Entre-temps, l'utilisateur voit tout de suite un statut et un chronomètre (« 1er retour » en quelques millisecondes).

## Limites connues

- L'API ne renvoie que les 500 premiers caractères de chaque chunk (`content_snippet`) : le tiroir ne montre pas le chunk entier.
- Stop pendant la recherche : la connexion est coupée immédiatement, mais le reranking déjà lancé dans un thread Python finit son
  calcul (un thread ne s'annule pas). Un échange interrompu n'est pas enregistré dans l'historique PostgreSQL.
- Seuils de confiance (0,85 / 0,70, `src/lib/confidence.ts`) repris du cours : à recalibrer d'après les scores réels du reranker.
- L'historique est une archive, pas une mémoire : l'API traite chaque question isolément (le LLM ne reçoit pas les échanges
  précédents). Reprendre une conversation regroupe seulement les nouveaux échanges sous le même `session_id`.
- Pas de suppression d'historique : l'API n'expose que la lecture. Un échange interrompu par Stop n'est pas enregistré.
- Si la base est indisponible, l'onglet Historique affiche l'erreur (HTTP 503) et le chat continue de fonctionner.
- Testé avec un serveur SSE simulé et un navigateur automatisé ; à valider sur le vrai backend avant la présentation.

## Scénario du Flash-Audit (5 min)

| Min | Action | À montrer / dire |
|---|---|---|
| 1 | Cliquer la question suggérée LVMH | Statut + chronomètre immédiats, puis tokens en direct ; TTFT perçu vs TTFT du LLM |
| 2 | Poser une 2e question, cliquer **Stop** dès les premiers mots | Texte conservé, « Génération interrompue », envoi à nouveau possible |
| 3 | Cliquer une pastille `[1]` dans le texte ou la barre de sources | Tiroir : fichier, page, score, extrait ; `Échap` ferme ; « Copier la référence » |
| 4 | Descendre au bandeau | KPIs, histogramme par étape (le Cross-Encoder domine), jauge de confiance |
| 5 | Ouvrir `useChatStream.ts` | Tampon + `requestAnimationFrame`, `AbortController`, union `SseEvent`, pas de reconnexion |

Lancer la première requête **avant** de parler (attente de 25 à 45 s) et garder une capture d'une réponse réussie en secours.

## Captures d'écran

À prendre sur le vrai backend (pas avec le mock), à enregistrer dans `docs/screenshots/` puis à décommenter :

<!--
![Streaming en direct](docs/screenshots/01-streaming.png)
![Tiroir de sources](docs/screenshots/02-source-drawer.png)
![Télémétrie](docs/screenshots/03-analytics.png)
![Bouton Stop](docs/screenshots/04-stop.png)
-->
