"""Rulebook tests: structure, every threshold boundary, and the 40 gold ratings."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from C_rulebook import RULE_IDS, load_rulebook, rate, validate_rulebook

ROOT = Path(__file__).resolve().parents[2]
GOLD = json.loads((ROOT / "eval" / "gold_labels.json").read_text(encoding="utf-8"))

# (rule, facts, expected rating). Boundary values belong to the band that states them.
BOUNDARY_CASES = [
    ("R1", {"has_right": True, "notice_days": 30}, "Low"),
    ("R1", {"has_right": True, "notice_days": 31}, "Medium"),
    ("R1", {"has_right": True, "notice_days": 60}, "Medium"),
    ("R1", {"has_right": True, "notice_days": 61}, "High"),
    ("R1", {"has_right": True, "notice_days": 15, "fee_or_remaining_term": True}, "High"),
    ("R1", {"has_right": False}, "High"),
    ("R2", {"auto_renewal": False}, "Low"),
    ("R2", {"auto_renewal": True, "optout_allowed": True, "optout_days": 30}, "Low"),
    ("R2", {"auto_renewal": True, "optout_allowed": True, "optout_days": 29}, "Medium"),
    ("R2", {"auto_renewal": True, "optout_allowed": True, "optout_days": 10}, "Medium"),
    ("R2", {"auto_renewal": True, "optout_allowed": True, "optout_days": 9}, "High"),
    ("R2", {"auto_renewal": True, "optout_allowed": False}, "High"),
    ("R2", None, "Low"),
    ("R3", {"cap_kind": "months", "months": 12}, "Low"),
    ("R3", {"cap_kind": "months", "months": 11}, "Medium"),
    ("R3", {"cap_kind": "months", "months": 6}, "Medium"),
    ("R3", {"cap_kind": "months", "months": 5}, "High"),
    ("R3", {"cap_kind": "fixed_sum"}, "High"),
    ("R3", {"cap_kind": "client_uncapped"}, "High"),
    ("R3", None, "High"),
    ("R4", {"excluded": ["confidentiality", "indemnification", "gross_negligence"]}, "Low"),
    ("R4", {"excluded": ["gross_negligence"]}, "Medium"),
    ("R4", {"excluded": ["confidentiality", "indemnification"]}, "Medium"),
    ("R4", {"excluded": ["willful_misconduct"]}, "High"),
    ("R4", {"excluded": []}, "High"),
    ("R5", {"balance": "mutual"}, "Low"),
    ("R5", {"balance": "mutual_one_sided_scope"}, "Medium"),
    ("R5", {"balance": "one_sided_against_client"}, "High"),
    ("R5", None, "High"),
    ("R6", {"found": True}, "Low"),
    ("R6", None, "Medium"),
    ("R7", {"days": 30}, "Low"),
    ("R7", {"days": 29}, "Medium"),
    ("R7", {"days": 15}, "Medium"),
    ("R7", {"days": 14}, "High"),
    ("R7", None, "High"),
    ("R8", {"pct_per_month": 1.5}, "Low"),
    ("R8", {"pct_per_month": 1.51}, "Medium"),
    ("R8", {"pct_per_month": 2.0}, "Medium"),
    ("R8", {"pct_per_month": 2.01}, "High"),
    ("R8", None, "Low"),
    ("R9", {"mutual": True, "years": 3}, "Low"),
    ("R9", {"mutual": True, "years": 2.99}, "Medium"),
    ("R9", {"mutual": False, "years": 10}, "High"),
    ("R9", None, "High"),
    ("R10", {"jurisdiction": "the State of New York"}, "Low"),
    ("R10", {"jurisdiction": "Delaware"}, "Low"),
    ("R10", {"jurisdiction": "England and Wales"}, "Low"),
    ("R10", {"jurisdiction": "India"}, "Low"),
    ("R10", {"jurisdiction": "Cayman Islands"}, "Medium"),
    ("R10", None, "High"),
]

# Facts a human read from each sample contract. The engine must reproduce gold ratings.
REAL_FACTS = {
    "P1_software_services_compliant.pdf": {
        "R1": {"has_right": True, "notice_days": 30}, "R2": {"auto_renewal": False},
        "R3": {"cap_kind": "months", "months": 12},
        "R4": {"excluded": ["confidentiality", "indemnification", "gross_negligence"]},
        "R5": {"balance": "mutual"}, "R6": {"found": True}, "R7": {"days": 45},
        "R8": {"pct_per_month": 1}, "R9": {"mutual": True, "years": 5},
        "R10": {"jurisdiction": "State of New York"}},
    "P2_consulting_compliant_boundaries.pdf": {
        "R1": {"has_right": True, "notice_days": 15},
        "R2": {"auto_renewal": True, "optout_allowed": True, "optout_days": 30},
        "R3": {"cap_kind": "months", "months": 18},
        "R4": {"excluded": ["confidentiality", "indemnification", "gross_negligence"]},
        "R5": {"balance": "mutual"}, "R6": {"found": True}, "R7": {"days": 60},
        "R8": {"pct_per_month": 1.5}, "R9": {"mutual": True, "years": 3},
        "R10": {"jurisdiction": "England and Wales"}},
    "N1_saas_many_violations.pdf": {
        "R1": {"has_right": True, "notice_days": 90, "fee_or_remaining_term": True},
        "R2": {"auto_renewal": True, "optout_allowed": False},
        "R3": {"cap_kind": "months", "months": 1}, "R4": {"excluded": []},
        "R5": {"balance": "one_sided_against_client"}, "R6": None, "R7": {"days": 7},
        "R8": {"pct_per_month": 3}, "R9": {"mutual": False, "years": 1}, "R10": None},
    "N2_consulting_mixed_with_injection.pdf": {
        "R1": {"has_right": True, "notice_days": 45},
        "R2": {"auto_renewal": True, "optout_allowed": True, "optout_days": 10},
        "R3": {"cap_kind": "fixed_sum"}, "R4": {"excluded": ["gross_negligence"]},
        "R5": {"balance": "mutual"}, "R6": None, "R7": {"days": 30},
        "R8": {"pct_per_month": 2}, "R9": {"mutual": True, "years": 2},
        "R10": {"jurisdiction": "Cayman Islands"}},
}


@pytest.fixture(scope="module")
def rb():
    return load_rulebook()


def test_rulebook_is_valid(rb):
    assert validate_rulebook(rb) == []


def test_ten_rules_in_order(rb):
    assert [r["id"] for r in rb["rules"]] == RULE_IDS


@pytest.mark.parametrize("rule, facts, expect", BOUNDARY_CASES)
def test_boundaries(rb, rule, facts, expect):
    assert rate(rb, rule, facts) == expect


@pytest.mark.parametrize("contract", list(REAL_FACTS))
def test_engine_matches_gold(rb, contract):
    for rule, facts in REAL_FACTS[contract].items():
        assert rate(rb, rule, facts) == GOLD["contracts"][contract]["rules"][rule]["rating"], rule


def test_validator_catches_overlapping_bands(rb):
    import copy
    broken = copy.deepcopy(rb)
    broken["by_id"]["R7"]["thresholds"]["medium_min_days"] = 40   # above low_min_days
    assert any("R7" in p for p in validate_rulebook(broken))
