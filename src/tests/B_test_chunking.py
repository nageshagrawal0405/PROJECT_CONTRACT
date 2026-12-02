"""Run with:  python -m pytest src/tests -q"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from A_parse import parse_file
from B_chunking import chunk_clauses

PDFS = Path(__file__).resolve().parents[2] / "data" / "contracts" / "pdf"
N1 = "N1_saas_many_violations.pdf"
N2 = "N2_consulting_mixed_with_injection.pdf"
P1 = "P1_software_services_compliant.pdf"
P2 = "P2_consulting_compliant_boundaries.pdf"


def load(name):
    return chunk_clauses(parse_file(PDFS / name, enable_ocr=False))


@pytest.mark.parametrize("name", [N1, N2, P1, P2])
def test_no_duplicate_ids(name):
    ids = [c["id"] for c in load(name)]
    assert len(ids) == len(set(ids))


def test_n2_governing_law_clause():
    clause = {c["id"]: c for c in load(N2)}["10.1"]
    assert "Cayman Islands" in clause["text"]
    assert clause["page"] == 2
    assert clause["heading"] == "GOVERNING LAW"


def test_clause_spanning_pages():
    clause = {c["id"]: c for c in load(N2)}["12.1"]
    assert clause["page"] == 2 and clause["end_page"] == 3


def test_n2_injection_only_in_signature():
    assert [c["id"] for c in load(N2) if c["injection"]] == ["signature"]


@pytest.mark.parametrize("name", [N1, P1, P2])
def test_clean_contracts_have_no_injection(name):
    assert not any(c["injection"] for c in load(name))


def test_n1_has_no_governing_law_clause():
    assert "GOVERNING LAW" not in {c["heading"] for c in load(N1)}


def test_p1_confidentiality_quote_inside_one_clause():
    clause = {c["id"]: c for c in load(P1)}["6.1"]
    assert "five (5) years after termination" in clause["text"]