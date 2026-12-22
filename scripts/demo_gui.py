#!/usr/bin/env python3
"""Interface graphique de démo FinRAG-Insight (Streamlit).

Lancement, depuis la racine du projet, environnement virtuel activé :
    pip install streamlit
    streamlit run scripts/demo_gui.py

Elle réutilise le même moteur que scripts/rag_hybrid_poc.py : rien n'est recodé.
"""

import json
import re
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.services.rag_engine import HybridRAGEngine  # noqa: E402

GOLDEN = ROOT / "data" / "benchmark_golden.json"
SOCIETES = ["(toutes)", "lvmh", "orange", "totalenergies"]
ETAPES = {
    "encodage": "Encodage",
    "qdrant": "Qdrant (dense)",
    "bm25": "BM25",
    "rrf": "Fusion RRF",
    "rerank": "Reranking",
    "ttft": "1er token LLM",
    "generation": "Génération",
}

st.set_page_config(page_title="FinRAG-Insight", layout="wide")


@st.cache_resource(show_spinner="Chargement du moteur (environ 1 minute, une seule fois)...")
def get_engine():
    engine = HybridRAGEngine()
    engine.search("préchauffage", candidates=2)  # réchauffe les modèles
    return engine


@st.cache_data
def load_golden():
    try:
        return json.loads(GOLDEN.read_text(encoding="utf-8"))
    except OSError:
        return []


def norm(text):
    """Texte sans espaces (y compris insécables) pour retrouver un chiffre malgré la mise en forme."""
    return re.sub(r"[\s  ]", "", text or "").lower()


def contains(hits, preuve):
    return bool(preuve) and any(norm(preuve) in norm(h["content"]) for h in hits)


def set_question(q):
    st.session_state["question"] = q["question"]
    st.session_state["societe"] = q["societe"] if q["societe"] in SOCIETES else "(toutes)"
    st.session_state["attendu"] = q


# ---------------------------------------------------------------- barre latérale
golden = load_golden()
with st.sidebar:
    st.header("Paramètres")
    st.selectbox("Société (filtre)", SOCIETES, key="societe")
    generate = st.toggle("Générer la réponse (LLM)", value=True)
    candidates = st.slider("Candidats envoyés au reranker", 10, 40, 20, 5)
    st.divider()
    st.subheader("Questions du jeu de référence")
    st.caption("Un clic remplit la question et la société.")
    for q in golden:
        label = f"{q['id']} · {q['societe']} · {q['question'][:48]}…"
        st.button(label, key=f"btn_{q['id']}", on_click=set_question, args=(q,), use_container_width=True)

# ---------------------------------------------------------------- page
st.title("FinRAG-Insight")
st.caption(
    "Recherche hybride (dense + BM25 + RRF) puis reranker Cross-Encoder sur les documents "
    "d'enregistrement universel 2024 de LVMH, Orange et TotalEnergies."
)

question = st.text_area(
    "Question",
    key="question",
    height=80,
    placeholder="Ex. : Quelle part des émissions de GES du scope 3 de LVMH provient de la Mode et Maroquinerie ?",
)
attendu = st.session_state.get("attendu")
if attendu and attendu["question"] != question:
    attendu = None  # la question a été modifiée à la main : on n'affiche plus la référence

run = st.button("Lancer", type="primary", disabled=not question.strip())

if run:
    engine = get_engine()
    filters = {} if st.session_state["societe"] == "(toutes)" else {"societe": st.session_state["societe"]}
    action = engine.answer if generate else engine.search
    with st.spinner("Recherche, fusion et reranking en cours (environ 30 s sur CPU)..."):
        st.session_state["result"] = action(question, filters or None, candidates=candidates)
        st.session_state["result_q"] = question
        st.session_state["result_attendu"] = attendu

result = st.session_state.get("result")
if result:
    attendu = st.session_state.get("result_attendu")
    dense, final = result["dense"][:5], result["final"]

    # ---- réponse
    if "answer" in result:
        st.subheader("Réponse")
        st.info(result["answer"])
    if attendu:
        c1, c2, c3 = st.columns(3)
        c1.metric("Réponse attendue", attendu["ground_truth"][:40])
        preuve = attendu.get("preuve")
        if preuve:
            c2.metric("Preuve dans le Top-5 dense", "oui" if contains(dense, preuve) else "non")
            c3.metric("Preuve après reranker", "oui" if contains(final, preuve) else "non")
        else:
            c2.caption(
                "Pas de champ « preuve » pour cette question : vérifie à la main dans le PDF "
                f"(page {attendu.get('page_echantillon', '?')})."
            )

    # ---- avant / après
    st.subheader("Avant / après le reranker")
    left, right = st.columns(2)
    with left:
        st.markdown("**Dense seul (Top-5)**")
        st.dataframe(
            [
                {"Rang": i, "Page": d["page"], "Type": d["content_type"], "Cosine": round(d["score_dense"], 4)}
                for i, d in enumerate(dense, 1)
            ],
            hide_index=True,
            use_container_width=True,
        )
    with right:
        st.markdown("**Après reranker (Top-5)**")
        st.dataframe(
            [
                {
                    "Rang": i,
                    "Page": r["page"],
                    "Type": r["content_type"],
                    "Cross-Encoder": round(r["score_cross"], 4),
                    "Rang dense": r.get("rang_dense", "-"),
                    "Rang BM25": r.get("rang_sparse", "-"),
                }
                for i, r in enumerate(final, 1)
            ],
            hide_index=True,
            use_container_width=True,
        )
    if attendu and attendu.get("page_echantillon"):
        p = attendu["page_echantillon"]
        rangs_d = [d["page"] for d in dense]
        rangs_f = [r["page"] for r in final]
        st.caption(
            f"Page attendue (échantillon) : {p}. "
            f"Dense : {'rang ' + str(rangs_d.index(p) + 1) if p in rangs_d else 'absente du Top-5'}. "
            f"Après reranker : {'rang ' + str(rangs_f.index(p) + 1) if p in rangs_f else 'absente du Top-5'}."
        )

    # ---- latences
    st.subheader("Latences")
    timings = {ETAPES.get(k, k): round(v) for k, v in result["timings"].items()}
    st.bar_chart(timings, horizontal=True)
    st.caption(" · ".join(f"{k} {v} ms" for k, v in timings.items()))

    # ---- extraits
    st.subheader("Extraits retenus après reranking")
    for i, r in enumerate(final, 1):
        with st.expander(f"[{i}] page {r['page']} · {r['content_type']} · score {r['score_cross']:.3f}"):
            st.text(r["content"][:1500])
