# Contract Review Agent - Week 1

Client-side contract review against Playbook v1 (Northwind Retail Pvt Ltd), 10 rules.
Week 1 builds everything the agent will stand on: rulebook, rating engine, ingestion,
retrieval, 40 synthetic contracts and an evaluation.

## Setup (Windows, VS Code terminal)
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt

## Run everything
    python scripts\run_week1.py

## Folder map
    data/contracts/pdf/         4 sample contracts (P1, P2, N1, N2)
    data/contracts/synthetic/   40 generated contracts (S01..S40)
    data/playbook/              playbook_v1.pdf
    data/rulebook/rulebook.json the 10 rules as data (single source of truth)
    data/questions/             10 retrieval questions
    data/index/chunks.jsonl     built clause index
    src/A_parse.py              file -> text (multi-format, injection flags)
    src/B_chunking.py           text -> numbered clauses
    src/C_rulebook.py           rulebook loader + validator + rating engine
    src/D_ingest.py             parse + chunk + quarantine -> chunk records
    src/E_retrieve.py           BM25, vector, hybrid (RRF)
    src/F_synthetic.py          synthetic contract generator
    src/pdf_writer.py           lines -> real PDF
    src/tests/                  pytest suites
    eval/                       gold labels, score.py, eval_retrieval.py
    scripts/                    runnable steps
    docs/                       step-by-step PDF guide

## Notes
* Gold labels for synthetic contracts come from the same rating engine that is tested
  against the 4 hand-labelled contracts, so they check consistency and retrieval, not
  independent legal judgement.
* The default "vector" search is TF-IDF (offline). For true semantic vectors install
  sentence-transformers and run `python eval/eval_retrieval.py --embedder st`.
