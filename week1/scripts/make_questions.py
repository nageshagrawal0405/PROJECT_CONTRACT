"""Step 7: write the 10 retrieval questions (one per rule) to data/questions/questions.json.
The question text lives in rulebook.json, so there is one source of truth."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from C_rulebook import load_rulebook

rb = load_rulebook()
questions = [{"id": f"Q{i}", "rule_id": r["id"], "question": r["question"],
              "keyword_query": r["retrieval_query"]} for i, r in enumerate(rb["rules"], start=1)]
out = ROOT / "data" / "questions" / "questions.json"
out.write_text(json.dumps(questions, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"wrote {len(questions)} questions to {out}")
