# Hybrid Retrieval

Hybrid mode combines:

- Qdrant vector retrieval.
- Local BM25-style lexical retrieval over `data/processed/chunks.jsonl`.
- Reciprocal Rank Fusion with `HYBRID_RRF_K=60`.
- Existing deterministic post-ranking.

Run:

```bash
python -m src.retrieval.lexical_search "P1 stolen laptop MFA" --debug
python -m src.retrieval.hybrid_search "What should I do if my laptop was stolen?" --debug-ranking
```

API and Streamlit support `retrieval_mode`: `hybrid`, `vector`, or `lexical`.

Optional filters apply to both vector and lexical retrieval where possible:

- `topic`
- `subtopic`
- `confidentiality`
- `source_type`
- `authority_rank_lte`

Hybrid results preserve `vector_score`, `lexical_score`, `rrf_score`, `retrieval_sources`, and post-ranking reasons for observability.
