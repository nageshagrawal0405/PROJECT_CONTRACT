"""Step 4: validate the rulebook and prove every rule rates correctly.
Run:  python scripts/validate_rulebook.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "tests"))
from C_rulebook import load_rulebook, rate, validate_rulebook
from test_rulebook import BOUNDARY_CASES, REAL_FACTS, GOLD

rb = load_rulebook()
problems = validate_rulebook(rb)
print("Structure:", "OK" if not problems else problems)

bad = 0
for rid, facts, expect in BOUNDARY_CASES:
    got = rate(rb, rid, facts)
    if got != expect:
        bad += 1
        print(f"  FAIL boundary {rid} {facts}: expected {expect}, got {got}")
print(f"Boundary cases: {len(BOUNDARY_CASES) - bad}/{len(BOUNDARY_CASES)} correct")

total = ok = 0
for contract, facts_by_rule in REAL_FACTS.items():
    for rid, facts in facts_by_rule.items():
        total += 1
        want = GOLD["contracts"][contract]["rules"][rid]["rating"]
        got = rate(rb, rid, facts)
        if got == want:
            ok += 1
        else:
            print(f"  FAIL {contract} {rid}: gold {want}, engine {got}")
print(f"Gold cross-check (4 contracts x 10 rules): {ok}/{total} correct")
sys.exit(0 if not problems and not bad and ok == total else 1)
