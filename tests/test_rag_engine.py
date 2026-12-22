"""Tests sans modèle ni réseau : composants simulés."""

import asyncio
import io
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.services.rag_engine as E  # noqa: E402


class Vec(list):
    def tolist(self):
        return list(self)


class FakeEmbedder:
    def encode(self, query, **kwargs):
        return Vec([0.0])


class FakeReranker:
    def predict(self, pairs, **kwargs):
        return [1.0 if "cuivre" in p[1] else 0.1 for p in pairs]


class FakeBM25:
    def __init__(self, corpus):
        self.corpus = corpus

    def get_scores(self, query):
        return [sum(t in doc for t in query) for doc in self.corpus]


def point(i, text, societe="lvmh"):
    return types.SimpleNamespace(
        payload={
            "chunk_id": f"c{i}",
            "content": text,
            "page": i,
            "source": "x.pdf",
            "societe": societe,
            "content_type": "text",
        },
        score=1 - i / 100,
    )


DOCS = [point(i, "texte général") for i in range(1, 30)] + [point(30, "9,1 tonnes de cuivre")]


class FakeClient:
    def scroll(self, collection_name, limit, offset, **kwargs):
        start = offset or 0
        return DOCS[start : start + 10], (start + 10 if start + 10 < len(DOCS) else None)

    def query_points(self, **kwargs):
        return types.SimpleNamespace(points=DOCS[: kwargs["limit"]])


def make_engine():
    return E.HybridRAGEngine(client=FakeClient(), embedder=FakeEmbedder(), reranker=FakeReranker(), bm25_class=FakeBM25)


def fake_stream(monkeypatch, *tokens):
    monkeypatch.setenv("LLM_BASE_URL", "http://x/v1")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "m")
    lines = "".join(f'data: {{"choices":[{{"delta":{{"content":"{t}"}}}}]}}\n\n' for t in tokens) + "data: [DONE]\n"
    monkeypatch.setattr(E.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(lines.encode()))


def test_tokenize_garde_les_nombres_et_retire_accents():
    assert E.tokenize("L’énergie : 1 759 210 MWh") == ["energie", "1759210", "mwh"]


def test_rrf_favorise_le_document_present_dans_les_deux_voies():
    fused = E.rrf_fuse([{"chunk_id": "a"}, {"chunk_id": "b"}], [{"chunk_id": "b"}])
    assert fused[0]["chunk_id"] == "b"
    assert abs(fused[0]["score_rrf"] - (1 / 62 + 1 / 61)) < 1e-12


def test_plain_table_retire_la_syntaxe_markdown():
    assert "|" not in E.plain_table("| a | b |\n|---|---|\n| 1 | 2 |")


def test_recherche_hybride_et_reranking():
    result = make_engine().search("quantité de cuivre")
    assert len(result["dense"]) == 20 and len(result["fused"]) == 20 and len(result["final"]) == 5
    assert result["final"][0]["chunk_id"] == "c30"


def test_filtre_societe_sur_bm25():
    engine = make_engine()
    assert engine.sparse_search("cuivre", filters={"societe": "orange"}) == []


def test_reponse_complete(monkeypatch):
    fake_stream(monkeypatch, "Bon", "jour")
    assert make_engine().answer("cuivre")["answer"] == "Bonjour"


def test_query_rag_diffuse_les_morceaux(monkeypatch):
    fake_stream(monkeypatch, "Bon", "jour")
    E._engine = make_engine()

    async def collect():
        return [token async for token in E.query_rag("cuivre")]

    assert asyncio.run(collect()) == ["Bon", "jour"]


def test_erreur_claire_sans_cle(monkeypatch):
    for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.setenv(name, "")
    try:
        E.llm_settings()
        assert False, "aurait dû échouer"
    except RuntimeError as exc:
        assert "LLM_API_KEY" in str(exc)
