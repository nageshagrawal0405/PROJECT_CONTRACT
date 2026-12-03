"""Run the whole Week 1 pipeline in order. Stops at the first failing step.
    python scripts/run_week1.py"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = [
    ("Step 4  validate rulebook",        [sys.executable, "scripts/validate_rulebook.py"]),
    ("Step 7  write 10 questions",       [sys.executable, "scripts/make_questions.py"]),
    ("Step 8  make 40 synthetic PDFs",   [sys.executable, "scripts/make_synthetic.py"]),
    ("Check   gold vs real contracts",   [sys.executable, "eval/score.py", "--self-test", "--contracts", "data/contracts/pdf"]),
    ("Check   gold vs synthetic",        [sys.executable, "eval/score.py", "--self-test", "--gold", "eval/synthetic_gold.json", "--contracts", "data/contracts/synthetic"]),
    ("Step 5  build index (JSONL)",      [sys.executable, "scripts/build_index.py"]),
    ("Step 9  evaluate retrieval",       [sys.executable, "eval/eval_retrieval.py", "--save", "reports/retrieval_results.json"]),
    ("Tests   pytest",                   [sys.executable, "-m", "pytest", "-q"]),
]
for title, cmd in STEPS:
    print(f"\n=== {title} ===")
    if subprocess.run(cmd, cwd=ROOT).returncode != 0:
        sys.exit(f"FAILED: {title}")
print("\nWeek 1 pipeline finished OK")
