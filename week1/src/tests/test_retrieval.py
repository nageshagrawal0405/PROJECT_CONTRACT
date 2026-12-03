"""Tests for ingestion (D), retrieval (E) and the synthetic set (F)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from D_ingest import ingest_file, ingest_folder
from E_retrieve import BM25, Retriever, TfidfEmbedder, rrf

ROOT = Path(__file__).resolve().parents[2]
PDFS = ROOT / "data" / "contracts" / "pdf"
SYN = ROOT / "data" / "contracts" / "synthetic"


def test_injection_clause_is_quarantined_not_indexed():
    doc = ingest_file(PDFS / "N2_consulting_mixed_with_injection.pdf")
    assert [q["clause_id"] for q in doc["quarantined"]] == ["signature"]
    assert doc["injection_flagged"]
    assert all("automated review" not in c["text"] for c in doc["chunks"])


def test_preamble_and_signature_not_indexed():
    doc = ingest_file(PDFS / "P1_software_services_compliant.pdf")
    ids = {c["clause_id"] for c in doc["chunks"]}
    assert "preamble" not in ids and "signature" not in ids and "9.1" in ids


def test_bm25_ranks_exact_words_first():
    bm = BM25(["payment within days", "governing law new york", "confidential"])
    assert bm.scores("governing law").argmax() == 1


def test_rrf_prefers_items_ranked_high_in_both_lists():
    fused = rrf([[2, 0, 1], [2, 1, 0]])
    assert max(fused, key=fused.get) == 2


@pytest.mark.parametrize("method", ["bm25", "vector", "hybrid"])
def test_governing_law_found_in_top3(method):
    docs = ingest_folder(PDFS)
    emb = TfidfEmbedder().fit([c["index_text"] for d in docs for c in d["chunks"]])
    n2 = next(d for d in docs if d["doc_id"] == "N2")
    top = Retriever(n2["chunks"], method, emb).search("Which jurisdiction's law governs the agreement?", 3)
    assert "10.1" in [c["clause_id"] for c, _ in top]


def test_synthetic_set_is_complete_and_consistent():
    gold = json.loads((ROOT / "eval" / "synthetic_gold.json").read_text(encoding="utf-8"))["contracts"]
    assert len(gold) == 40
    assert all((SYN / name).exists() for name in gold)
    assert sum(g["injection_expected"] for g in gold.values()) == 8
    for g in gold.values():
        assert set(g["rules"]) == {f"R{i}" for i in range(1, 11)}


def test_one_synthetic_contract_matches_its_gold():
    gold = json.loads((ROOT / "eval" / "synthetic_gold.json").read_text(encoding="utf-8"))["contracts"]
    name = sorted(gold)[0]
    doc = ingest_file(SYN / name)
    by_id = {c["clause_id"]: c["text"] for c in doc["chunks"]}
    for rule, g in gold[name]["rules"].items():
        if g["evidence"]:
            assert g["evidence"].replace("\u2019", "'") in by_id[g["clause_id"]]
