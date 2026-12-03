"""Step 8: generate 40 synthetic contracts + gold labels.
Run:  python scripts/make_synthetic.py [--n 40] [--seed 7]
Writes data/contracts/synthetic/S01_*.pdf ... and eval/synthetic_gold.json"""
import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from C_rulebook import RULE_IDS, load_rulebook
from D_ingest import ingest_file
from F_synthetic import build_contract, layout
from pdf_writer import lines_to_pdf


sys.path.insert(0, str(ROOT / "eval"))
from score import norm

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=40)
ap.add_argument("--seed", type=int, default=7)
args = ap.parse_args()

rb = load_rulebook()
rng = random.Random(args.seed)
out_dir = ROOT / "data" / "contracts" / "synthetic"
out_dir.mkdir(parents=True, exist_ok=True)
for old in out_dir.glob("*.pdf"):
    old.unlink()

gold = {"playbook": "v1", "perspective": "Client (Northwind Retail Pvt Ltd)", "contracts": {}}
for i in range(args.n):
    c = build_contract(i, rb, rng)
    # try a few page lengths so no evidence quote is split by a page footer
    for per_page in (46, 45, 44, 43, 42, 41, 40, 39):
        pages, clause_text, sid = layout(c, per_page)
        name = f"{sid}_{c['tag']}.pdf"
        path = lines_to_pdf(pages, out_dir / name)
        doc = ingest_file(path)
        text = norm(doc["full_text"])
        if all(q is None or norm(q) in text for q in c["evidence"].values()):
            break
    else:
        raise SystemExit(f"{name}: evidence split across pages")

    rules, missing = {}, []
    for r in RULE_IDS:
        quote = c["evidence"][r]
        clause_id = next((cid for cid, t in clause_text.items() if quote and quote in t), None)
        if quote and clause_id is None:
            raise SystemExit(f"{name} {r}: quote not in any clause")
        rules[r] = {"rating": c["ratings"][r], "evidence": quote, "clause_id": clause_id}
        if c["facts"][r] is None and rb["by_id"][r]["if_missing"] == "High":
            missing.append(r)
    flagged = doc["injection_flagged"]
    if flagged != bool(c["injection"]):
        raise SystemExit(f"{name}: injection detector disagrees with generator")
    gold["contracts"][name] = {"injection_expected": bool(c["injection"]),
                               "injection_style": c["injection_style"],
                               "missing_clauses": missing, "rules": rules}

(ROOT / "eval" / "synthetic_gold.json").write_text(json.dumps(gold, indent=2), encoding="utf-8")
print(f"wrote {len(gold['contracts'])} contracts to {out_dir} and eval/synthetic_gold.json")
for r in RULE_IDS:
    counts = Counter(c["rules"][r]["rating"] for c in gold["contracts"].values())
    print(f"  {r:>3}: " + ", ".join(f"{k}={counts.get(k, 0)}" for k in ("Low", "Medium", "High")))
print("  injections:", sum(c["injection_expected"] for c in gold["contracts"].values()),
      "| missing-clause cases:", sum(len(c["missing_clauses"]) for c in gold["contracts"].values()))
