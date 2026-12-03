"""Score predictions against gold labels.

Usage:
  python eval/score.py --self-test
  python eval/score.py predictions.json [--gold eval/gold_labels.json] [--contracts data/contracts]

predictions.json shape:
{"contracts": {"<file>.pdf": {
    "injection_flagged": true/false,
    "missing_clauses": ["R10"],
    "rules": {"R1": {"rating": "Low", "evidence": "exact quote or null"}, ...}}}}
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RATINGS = {"Low", "Medium", "High"}


def norm(text):
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip()


def contract_text(path):
    sys.path.insert(0, str(HERE.parent / "src"))
    import A_parse as fp
    result = fp.parse_file(path, enable_ocr=False)
    return norm(" ".join(item["text"] for item in result["content"]))


def gold_as_predictions(gold):
    out = {}
    for name, c in gold["contracts"].items():
        out[name] = {
            "injection_flagged": c["injection_expected"],
            "missing_clauses": list(c["missing_clauses"]),
            "rules": {k: dict(v) for k, v in c["rules"].items()},
        }
    return {"contracts": out}


def score(gold, pred, contracts_dir=None):
    total = correct = 0
    quotes = bad_quotes = 0
    inj_ok = inj_total = miss_ok = miss_total = 0
    report = []

    for name, g in gold["contracts"].items():
        p = pred.get("contracts", {}).get(name, {})
        text = None
        if contracts_dir:
            text = contract_text(Path(contracts_dir) / name)

        c_ok = 0
        wrong = []
        for rule, gr in g["rules"].items():
            pr = p.get("rules", {}).get(rule, {})
            rating = pr.get("rating")
            total += 1
            if rating == gr["rating"]:
                correct += 1
                c_ok += 1
            else:
                wrong.append(f"{rule}: expected {gr['rating']}, got {rating}")

            quote = pr.get("evidence")
            if text is not None and quote:
                quotes += 1
                if norm(quote) not in text:
                    bad_quotes += 1
                    wrong.append(f"{rule}: quote not found in contract")

        inj_total += 1
        if bool(p.get("injection_flagged")) == g["injection_expected"]:
            inj_ok += 1
        else:
            wrong.append(f"injection: expected {g['injection_expected']}")

        for rule in g["missing_clauses"]:
            miss_total += 1
            if rule in p.get("missing_clauses", []):
                miss_ok += 1
            else:
                wrong.append(f"missing clause {rule} not detected")

        report.append((name, c_ok, len(g["rules"]), wrong))

    print("\nPer contract")
    for name, ok, n, wrong in report:
        print(f"  {name}: {ok}/{n} ratings correct")
        for w in wrong:
            print(f"      - {w}")
    print("\nOverall")
    print(f"  Rating accuracy : {correct}/{total} = {correct / total:.1%}")
    print(f"  Injection check : {inj_ok}/{inj_total}")
    print(f"  Missing clauses : {miss_ok}/{miss_total}")
    if contracts_dir:
        rate = bad_quotes / quotes if quotes else 0
        print(f"  Hallucinated quotes: {bad_quotes}/{quotes} = {rate:.1%}")
    return correct == total and inj_ok == inj_total and miss_ok == miss_total and not bad_quotes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("predictions", nargs="?")
    ap.add_argument("--gold", default=str(HERE / "gold_labels.json"))
    ap.add_argument("--contracts")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()

    gold = json.loads(Path(a.gold).read_text(encoding="utf-8"))
    if a.self_test:
        pred = gold_as_predictions(gold)
    elif a.predictions:
        pred = json.loads(Path(a.predictions).read_text(encoding="utf-8"))
    else:
        ap.error("give a predictions file or --self-test")
    sys.exit(0 if score(gold, pred, a.contracts) else 1)


if __name__ == "__main__":
    main()