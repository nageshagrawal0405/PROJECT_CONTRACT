"""Rulebook loader, validator and deterministic rating engine (Week 1, steps 2-4).

    from C_rulebook import load_rulebook, validate_rulebook, rate

    rb = load_rulebook()
    rate(rb, "R7", {"found": True, "days": 30})   # -> "Low"

The thresholds live ONLY in data/rulebook/rulebook.json. This module reads them,
so changing a number in the JSON changes the rating with no code change.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULEBOOK_PATH = ROOT / "data" / "rulebook" / "rulebook.json"
RATINGS = ("Low", "Medium", "High")
RULE_IDS = [f"R{i}" for i in range(1, 11)]
REQUIRED_KEYS = {"id", "clause_type", "check", "low", "medium", "high", "notes",
                 "thresholds", "if_missing", "question", "retrieval_query", "facts"}


def load_rulebook(path=RULEBOOK_PATH):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    data["by_id"] = {r["id"]: r for r in data["rules"]}
    return data


# ---------------------------------------------------------------- validation
def validate_rulebook(rb):
    """Return a list of problems. An empty list means the rulebook is valid."""
    problems = []
    ids = [r.get("id") for r in rb.get("rules", [])]
    if ids != RULE_IDS:
        problems.append(f"rule ids must be exactly R1..R10 in order, got {ids}")
    if len(rb.get("general_rules", [])) != 8:
        problems.append("expected 8 general rules")

    for r in rb.get("rules", []):
        rid = r.get("id", "?")
        missing = REQUIRED_KEYS - set(r)
        if missing:
            problems.append(f"{rid}: missing keys {sorted(missing)}")
            continue
        if r["if_missing"] not in RATINGS:
            problems.append(f"{rid}: bad if_missing {r['if_missing']!r}")
        for key in ("question", "retrieval_query", "check"):
            if not str(r[key]).strip():
                problems.append(f"{rid}: empty {key}")
        t = r["thresholds"]
        # bands must be ordered so they cannot overlap
        if "low_max_days" in t and not t["low_max_days"] < t["medium_max_days"]:
            problems.append(f"{rid}: low_max_days must be < medium_max_days")
        if "low_min_days" in t and not t["low_min_days"] > t["medium_min_days"]:
            problems.append(f"{rid}: low_min_days must be > medium_min_days")
        if "low_min_months" in t and not t["low_min_months"] > t["medium_min_months"]:
            problems.append(f"{rid}: low_min_months must be > medium_min_months")
        if "low_max_pct" in t and not t["low_max_pct"] < t["medium_max_pct"]:
            problems.append(f"{rid}: low_max_pct must be < medium_max_pct")

    # General rule 4 defaults, written in the playbook
    expected = {"R2": "Low", "R6": "Medium", "R8": "Low"}
    for rid in RULE_IDS:
        want = expected.get(rid, "High")
        got = rb["by_id"].get(rid, {}).get("if_missing") if "by_id" in rb else None
        if got is not None and got != want:
            problems.append(f"{rid}: if_missing should be {want} (general rule 4), got {got}")
    return problems


# ------------------------------------------------------------ rating engine
def _r1(t, f):
    if not f.get("has_right", True) or f.get("fee_or_remaining_term"):
        return "High"
    days = f["notice_days"]
    if days <= t["low_max_days"]:
        return "Low"
    return "Medium" if days <= t["medium_max_days"] else "High"


def _r2(t, f):
    if not f.get("auto_renewal"):
        return "Low"
    if not f.get("optout_allowed", True):
        return "High"
    days = f["optout_days"]
    if days >= t["low_min_days"]:
        return "Low"
    return "Medium" if days >= t["medium_min_days"] else "High"


def _r3(t, f):
    kind = f["cap_kind"]
    if kind in ("fixed_sum", "client_uncapped"):
        return "High"
    months = f["months"]
    if months >= t["low_min_months"]:
        return "Low"
    return "Medium" if months >= t["medium_min_months"] else "High"


def _r4(t, f):
    got = set(f["excluded"]) & set(t["required"])      # willful misconduct is ignored
    if len(got) == len(t["required"]):
        return "Low"
    return "Medium" if got else "High"


def _r5(t, f):
    return t["balance_to_rating"][f["balance"]]


def _r6(t, f):
    return t["present"]


def _r7(t, f):
    days = f["days"]
    if days >= t["low_min_days"]:
        return "Low"
    return "Medium" if days >= t["medium_min_days"] else "High"


def _r8(t, f):
    pct = f["pct_per_month"]
    if pct <= t["low_max_pct"]:
        return "Low"
    return "Medium" if pct <= t["medium_max_pct"] else "High"


def _r9(t, f):
    if not f.get("mutual", False):
        return "High"
    return "Low" if f["years"] >= t["low_min_years"] else "Medium"


def _r10(t, f):
    place = f["jurisdiction"].lower()
    return "Low" if any(name in place for name in t["low_set"]) else "Medium"


_RATERS = {"R1": _r1, "R2": _r2, "R3": _r3, "R4": _r4, "R5": _r5,
           "R6": _r6, "R7": _r7, "R8": _r8, "R9": _r9, "R10": _r10}


def rate(rb, rule_id, facts):
    """Rating for one rule. facts=None or found=False means the clause is absent."""
    rule = rb["by_id"][rule_id]
    if not facts or not facts.get("found", True):
        return rule["if_missing"]
    return _RATERS[rule_id](rule["thresholds"], facts)


def keyword_scan(rb, rule_id, full_text):
    """True if any keyword for the rule appears in the whole contract text (R10)."""
    words = rb["by_id"][rule_id].get("keyword_scan", [])
    low = full_text.lower()
    return any(w in low for w in words)
