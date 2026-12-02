#!/usr/bin/env bash
# Vérifie en quelques secondes que tout est prêt pour la démo.
# Usage : bash scripts/demo_check.sh          (vérifications seules)
#         bash scripts/demo_check.sh --run    (puis lance la recherche interactive)
set -u
RUN="${1:-}"   # mémorisé tout de suite : « set -- » plus bas écrase $1
cd "$(dirname "$0")/.." || exit 1
EXPECTED="${EXPECTED_POINTS:-6143}"
FAIL=0
ok() { printf '  [OK] %s\n' "$1"; }
ko() { printf '  [KO] %s\n' "$1"; FAIL=1; }

echo "== FinRAG-Insight : vérifications avant démo =="
[ -f .env ] && ok ".env présent" || ko ".env absent (cp -n .env.example .env puis renseigner POSTGRES_PASSWORD)"
if grep -q '^POSTGRES_PASSWORD=.\+' .env 2>/dev/null; then ok "POSTGRES_PASSWORD renseigné"; else ko "POSTGRES_PASSWORD vide dans .env"; fi
[ -d .venv ] && ok "environnement virtuel .venv" || ko ".venv absent (python3 -m venv .venv)"

if docker info >/dev/null 2>&1; then
  ok "Docker répond"
  for svc in finrag-qdrant finrag-postgres; do
    st=$(docker inspect -f '{{.State.Health.Status}}' "$svc" 2>/dev/null || echo absent)
    [ "$st" = "healthy" ] && ok "$svc : healthy" || ko "$svc : $st"
  done
else
  ko "Docker ne répond pas (lancer Docker Desktop, attendre l'icône verte)"
fi

res=$(curl -s --max-time 5 http://localhost:6333/collections/finrag_docs | python3 -c "
import sys, json
try:
    r = json.load(sys.stdin)['result']
    print(r['points_count'], r.get('indexed_vectors_count'), r['status'])
except Exception:
    print('KO')" 2>/dev/null)
if [ -z "$res" ] || [ "$res" = "KO" ]; then
  ko "collection finrag_docs introuvable (Qdrant arrêté ou collection absente)"
else
  set -- $res
  [ "$1" = "$EXPECTED" ] && ok "finrag_docs : $1 points" || ko "finrag_docs : $1 points (attendu $EXPECTED)"
  [ "$2" = "$1" ] && ok "HNSW : $2 vecteurs indexés" || ko "HNSW : $2 vecteurs indexés sur $1"
  [ "$3" = "green" ] && ok "statut : green" || ko "statut : $3"
fi

branche=$(git status -sb 2>/dev/null | head -1)
echo "  [..] Git : ${branche:-hors dépôt}"
if [ -n "$(git status --short 2>/dev/null)" ]; then echo "  [..] Git : des modifications locales ne sont pas commitées"; fi

echo
if [ "$FAIL" -ne 0 ]; then
  echo "Corriger les [KO] ci-dessus avant la démo (voir docs/DEMO_SEANCE2.md, section « Plan B »)."
  exit 1
fi
echo "Tout est prêt."
if [ "$RUN" = "--run" ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate && exec python scripts/search_test.py --interactive
fi
