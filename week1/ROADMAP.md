# Roadmap
## Week 1 - foundations (DONE)
- [x] 1 Analyse the 10 rules
- [x] 2 Define JSON structure
- [x] 3 data/rulebook/rulebook.json
- [x] 4 Validate all 10 rules in Python (51 boundary cases + 40 gold ratings)
- [x] 5 RAG ingestion (src/D_ingest.py)
- [x] 6 BM25 + vector + hybrid retrieval (src/E_retrieve.py)
- [x] 7 10 questions
- [x] 8 40 synthetic contracts + gold
- [x] 9 Retrieval evaluation (Recall@k, MRR)
## Week 2 - agent (next)
- [ ] extract facts from retrieved clauses (regex for numbers, LLM for R4/R5/R6)
- [ ] verify quotes against contract text
- [ ] findings with rationale, suggested action, needs_human_review
