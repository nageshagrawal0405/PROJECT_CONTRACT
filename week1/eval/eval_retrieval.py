"""Step 9: measure retrieval quality.

For every contract and rule whose evidence exists, the gold clause is the chunk that
contains the gold evidence quote. A retriever is searched with the rule's question
(inside that one contract). We report:
    Recall@k  share of cases where the gold clause is in the top k results
    MRR       mean of 1/rank of the gold clause (higher is better, max 1.0)

Run:  python eval/eval_retrieval.py [--embedder tfidf|st] [--save reports/retrieval_results.json]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from D_ingest import ingest_folder
from E_retrieve import Retriever, SentenceTransformerEmbedder, TfidfEmbedder

KS = (1, 3, 5)
METHODS = ("bm25", "vector", "hybrid")


def norm(t):
    import re
    return re.sub(r"\s+", " ", t.replace("\u2019", "'")).strip()


def gold_clause(chunks, quote):
    return next((c["clause_id"] for c in chunks if norm(quote) in norm(c["text"])), None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", default="tfidf", choices=["tfidf", "st"])
    ap.add_argument("--save")
    a = ap.parse_args()

    questions = json.loads((ROOT / "data/questions/questions.json").read_text(encoding="utf-8"))
    sets = [("data/contracts/pdf", "eval/gold_labels.json"),
            ("data/contracts/synthetic", "eval/synthetic_gold.json")]
    cases, corpus = [], []                       # cases: (doc, rule, chunks, gold clause)
    for folder, gold_file in sets:
        gold = json.loads((ROOT / gold_file).read_text(encoding="utf-8"))["contracts"]
        for doc in ingest_folder(ROOT / folder):
            corpus += doc["chunks"]
            name = doc["file_name"]
            for rule, g in gold[name]["rules"].items():
                if g["evidence"]:
                    gc = gold_clause(doc["chunks"], g["evidence"])
                    if gc is None:
                        print(f"  note: {name} {rule} evidence is not inside an indexed chunk")
                        continue
                    cases.append((doc, rule, gc))

    texts = [c["index_text"] for c in corpus]
    embedder = (TfidfEmbedder() if a.embedder == "tfidf" else SentenceTransformerEmbedder()).fit(texts)
    qmap = {q["rule_id"]: q for q in questions}
    retrievers = {}
    results = {}
    for qtype in ("question", "keyword_query"):
        for method in METHODS:
            hits = {k: 0 for k in KS}
            rr, per_rule = 0.0, {}
            for doc, rule, gc in cases:
                key = (doc["doc_id"], method)
                if key not in retrievers:
                    retrievers[key] = Retriever(doc["chunks"], method, embedder)
                ranked = [c["clause_id"] for c, _ in retrievers[key].search(qmap[rule][qtype], k=max(KS))]
                rank = ranked.index(gc) + 1 if gc in ranked else None
                for k in KS:
                    hits[k] += bool(rank and rank <= k)
                rr += 1 / rank if rank else 0
                per_rule.setdefault(rule, []).append(bool(rank and rank <= 3))
            n = len(cases)
            results[f"{qtype}/{method}"] = {
                **{f"recall@{k}": round(hits[k] / n, 3) for k in KS}, "mrr": round(rr / n, 3),
                "weakest_rules_at3": {r: round(sum(v) / len(v), 2) for r, v in sorted(per_rule.items())
                                      if sum(v) / len(v) < 1.0}}
    print(f"\nRetrieval over {len(cases)} (contract, rule) cases, embedder={a.embedder}")
    print(f"{'query / method':<24}" + "".join(f"R@{k:<6}" for k in KS) + "MRR")
    for name, r in results.items():
        print(f"{name:<24}" + "".join(f"{r[f'recall@{k}']:<8.3f}" for k in KS) + f"{r['mrr']:.3f}")
    print("\nRules that miss the top 3 sometimes (hybrid, question):")
    print(" ", results["question/hybrid"]["weakest_rules_at3"] or "none")
    if a.save:
        Path(a.save).parent.mkdir(parents=True, exist_ok=True)
        Path(a.save).write_text(json.dumps({"cases": len(cases), "results": results}, indent=2))
    return results


if __name__ == "__main__":
    main()
