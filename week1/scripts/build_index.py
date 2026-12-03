"""Step 5: ingest every contract and save the chunk records to data/index/chunks.jsonl.
Also prints what was quarantined (suspected prompt injection)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from D_ingest import ingest_folder, save_jsonl

docs = []
for folder in ("data/contracts/pdf", "data/contracts/synthetic"):
    docs += ingest_folder(ROOT / folder)
out = save_jsonl(docs, ROOT / "data" / "index" / "chunks.jsonl")
print(f"{len(docs)} contracts, {sum(len(d['chunks']) for d in docs)} chunks -> {out}")
for d in docs:
    for q in d["quarantined"]:
        print(f"  quarantined {d['doc_id']} clause '{q['clause_id']}': {q['text'][-80:]}")
