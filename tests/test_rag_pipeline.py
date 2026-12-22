"""Pipeline RAG : validation des DTOs (Pydantic v2) et fusion RRF. Aucune dépendance externe."""

import pytest
from pydantic import ValidationError

from app.schemas.chat import QueryRequest, StreamChunkDTO
from app.services.rag_engine import rrf_fuse


# ---------- DTO : QueryRequest ----------
class TestQueryRequest:
    def test_valid_request_gets_defaults(self) -> None:
        req = QueryRequest(prompt="Quel est le CA d'Orange ?")
        assert req.top_k == 5 and req.filters is None and req.session_id

    @pytest.mark.parametrize("prompt", ["", "   ", "ab"])
    def test_empty_or_too_short_prompt_rejected(self, prompt: str) -> None:
        with pytest.raises(ValidationError):
            QueryRequest(prompt=prompt)

    def test_prompt_too_long_rejected(self) -> None:
        with pytest.raises(ValidationError):
            QueryRequest(prompt="x" * 2001)

    @pytest.mark.parametrize("top_k", [0, -1, 21, 100])
    def test_top_k_out_of_range_rejected(self, top_k: int) -> None:
        with pytest.raises(ValidationError):
            QueryRequest(prompt="question valide", top_k=top_k)

    @pytest.mark.parametrize("top_k", [1, 5, 20])
    def test_top_k_bounds_accepted(self, top_k: int) -> None:
        assert QueryRequest(prompt="question valide", top_k=top_k).top_k == top_k

    def test_unknown_field_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            QueryRequest(prompt="question valide", inconnu=1)  # type: ignore[call-arg]

    def test_filters_normalized_and_whitelisted(self) -> None:
        assert QueryRequest(prompt="question valide", filters={"societe": " LVMH "}).filters == {"societe": "lvmh"}
        with pytest.raises(ValidationError):
            QueryRequest(prompt="question valide", filters={"page": "3"})

    def test_empty_filters_become_none(self) -> None:
        assert QueryRequest(prompt="question valide", filters={}).filters is None

    def test_bad_session_id_rejected(self) -> None:
        with pytest.raises(ValidationError):
            QueryRequest(prompt="question valide", session_id="a b/c")


def test_stream_dto_serialization_drops_empty_fields() -> None:
    assert StreamChunkDTO(type="token", content="Bonjour").to_sse() == '{"type":"token","content":"Bonjour"}'
    with pytest.raises(ValidationError):
        StreamChunkDTO(type="inconnu")


# ---------- RRF ----------
def hit(chunk_id: str, **extra: float) -> dict:
    return {"chunk_id": chunk_id, **extra}


class TestRRF:
    def test_formula_is_sum_of_inverse_ranks(self) -> None:
        fused = rrf_fuse([hit("a"), hit("b")], [hit("b"), hit("c")], k=60)
        scores = {d["chunk_id"]: d["score_rrf"] for d in fused}
        assert scores["a"] == pytest.approx(1 / 61)
        assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
        assert scores["c"] == pytest.approx(1 / 62)

    def test_chunk_found_by_both_retrievers_wins(self) -> None:
        fused = rrf_fuse([hit("a"), hit("b")], [hit("b"), hit("c")])
        assert fused[0]["chunk_id"] == "b"

    def test_ranks_are_recorded_per_retriever(self) -> None:
        fused = {d["chunk_id"]: d for d in rrf_fuse([hit("a")], [hit("b"), hit("a")])}
        assert fused["a"]["rang_dense"] == 1 and fused["a"]["rang_sparse"] == 2 and "rang_dense" not in fused["b"]

    def test_scores_are_kept_but_do_not_change_ranking(self) -> None:
        fused = rrf_fuse([hit("a", score_dense=0.1)], [hit("b", score_sparse=99.0)])
        assert [d["chunk_id"] for d in fused] == ["a", "b"]  # rang 1 chacun, ordre d'insertion
        assert fused[0]["score_dense"] == 0.1 and fused[1]["score_sparse"] == 99.0

    def test_top_n_truncates(self) -> None:
        dense = [hit(f"d{i}") for i in range(10)]
        assert len(rrf_fuse(dense, [], top_n=3)) == 3

    def test_empty_inputs(self) -> None:
        assert rrf_fuse([], []) == []

    def test_one_empty_side_keeps_other_order(self) -> None:
        assert [d["chunk_id"] for d in rrf_fuse([], [hit("x"), hit("y")])] == ["x", "y"]
