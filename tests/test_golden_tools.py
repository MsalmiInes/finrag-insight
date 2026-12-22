import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import merge_golden  # noqa: E402
import propose_golden as P  # noqa: E402

CHUNK = {
    "chunk_id": "orange_2024_p50_c9",
    "societe": "orange",
    "page": 50,
    "exercice": 2024,
    "token_count": 120,
    "content": "| Endettement financier net | 22 482 | 27 002 |\n| Ratio | 1,5 |",
}


def test_candidat_accepte_si_la_preuve_est_dans_le_chunk():
    raw = 'Voici : {"question": "Quel est l\'endettement financier net d\'Orange en 2024 ?", "reponse": "22 482", "preuve": "Endettement financier net | 22 482"}'
    item = P.check_candidate(raw, CHUNK)
    assert item and item["page"] == 50 and item["valide_humainement"] is False


def test_candidat_refuse_si_la_preuve_est_inventee():
    raw = '{"question": "Quel est le chiffre d\'affaires d\'Orange en 2024 ?", "reponse": "40 milliards", "preuve": "chiffre affaires 40 milliards"}'
    assert P.check_candidate(raw, CHUNK) is None


def test_candidat_refuse_si_skip_ou_json_invalide():
    assert P.check_candidate('{"skip": true}', CHUNK) is None
    assert P.check_candidate("pas de json", CHUNK) is None


def test_selection_une_seule_fois_par_page_et_reproductible():
    docs = [{**CHUNK, "chunk_id": f"c{i}", "page": 10 + i % 4} for i in range(20)]
    a, b = P.select_chunks(docs, 3), P.select_chunks(docs, 3)
    assert [d["chunk_id"] for d in a] == [d["chunk_id"] for d in b]
    assert len({d["page"] for d in a}) == len(a)


def test_fusion_ajoute_seulement_les_valides_sans_doublon():
    gold = [{"id": "Q15", "question": "deja la ?", "societe": "lvmh"}]
    base = {"ground_truth": "x", "societe": "orange", "page": 5, "preuve": "p", "ground_truth_contexts": ["c"]}
    cands = [
        {**base, "question": "Nouvelle question ?", "valide_humainement": True},
        {**base, "question": "Pas validée ?", "valide_humainement": False},
        {**base, "question": "DEJA LA ?", "valide_humainement": True},
    ]
    new_gold, rest = merge_golden.merge(gold, cands)
    assert [g["id"] for g in new_gold] == ["Q15", "Q16"] and len(rest) == 1
    json.dumps(new_gold)
