# Retrieval Modes and Hybrid Ranking

The application exposes one retrieval contract with three selectable modes:
`vector`, `lexical`, and `hybrid`. API and Streamlit requests select the mode with
`retrieval_mode`; `RETRIEVAL_MODE` provides the environment default.

| Mode | Candidate source | Base `score` meaning | External dependency |
| --- | --- | --- | --- |
| `vector` | Qdrant nearest-neighbor search | vector similarity | Qdrant and embedding provider |
| `lexical` | local BM25-style search over `data/processed/chunks.jsonl` | per-query normalized lexical ranking score | none |
| `hybrid` | vector and lexical candidate lists fused by RRF | per-query normalized RRF ranking score | Qdrant and embedding provider |

## Pipeline

All modes end with the same deterministic post-ranking stage and return the top
requested results.

1. Classify query intent and apply optional metadata filters.
2. Retrieve candidates from the selected mode.
3. In hybrid mode, merge candidates by stable `chunk_id` and apply reciprocal
   rank fusion.
4. Apply deterministic authority, topic, preferred-document, and low-value-section
   adjustments.
5. Select bounded, non-duplicate context chunks for answerability and generation.

Supported filters are `topic`, `subtopic`, `department`, `confidentiality`,
`source_type`, and `authority_rank_lte`. Filters are applied to both retrieval
branches where possible.

## Lexical retrieval

Lexical mode tokenizes the query and corpus, calculates BM25-style term scores,
and includes deterministic phrase/title/section signals. Results retain two
different values:

- `lexical_score`: the raw BM25-style score used to rank lexical candidates.
- `score`: `lexical_score / best_lexical_score_for_this_query`, rounded for the
  common retrieval interface.

The top base score is therefore normally `1.0`, including for unsupported
questions. This is expected normalization behavior, not 100% confidence.

The parsed lexical index is cached per resolved chunk-file path. Cache validity
uses file modification time, change time, and size; a changed file invalidates
and rebuilds the entry. Cache diagnostics report hit, invalidation, freshness,
and document count without exposing an absolute local path.

Run a local query with:

```bash
.venv/bin/python -m src.retrieval.lexical_search \
  "P1 stolen laptop MFA" --debug
```

## Vector retrieval

Vector mode embeds the query, searches Qdrant, and records Qdrant similarity as
both the base `score` and `vector_score`. This is the only mode in which a base
score can be interpreted directly as vector similarity.

The configured collection and embedding model/dimensions must match the indexed
corpus. A successful lexical run does not verify vector collection health,
embedding compatibility, or vector ranking quality.

## Reciprocal rank fusion

Hybrid mode requests vector and lexical candidates independently. For each
unique `chunk_id`, reciprocal rank fusion computes:

```text
rrf_score(chunk) = sum(1 / (rrf_k + rank_in_branch))
```

Only branches containing the chunk contribute. The default is `rrf_k=60`.
Candidates are sorted by raw `rrf_score`, with component scores and `chunk_id`
providing deterministic tie-breaking. The common base `score` is then
`rrf_score / best_rrf_score_for_this_query`.

Hybrid results preserve:

- `vector_score`: actual vector similarity when present;
- `lexical_score`: raw lexical score when present;
- `rrf_score`: raw fusion score;
- `score`: normalized RRF ranking value;
- `retrieval_sources`: contributing branches;
- post-ranking reasons and numeric adjustments.

Run a hybrid query with:

```bash
.venv/bin/python -m src.retrieval.hybrid_search \
  "What should I do if my laptop was stolen?" --debug-ranking
```

## Post-ranking and guardrail semantics

Post-ranking starts from the mode-specific base `score` and applies small,
deterministic boosts or penalties for query intent, internal procedures, official
supporting guidance, topic alignment, preferred documents, and front matter or
resource lists. The resulting `adjusted_score` is for ordering and traceability;
it is not a calibrated probability.

Pre-generation guardrails keep the score types separate:

- `RAG_MIN_ADJUSTED_SCORE` applies to the adjusted ranking value in every mode.
- `RAG_MIN_VECTOR_SCORE` applies only when an actual vector similarity is
  available (vector or hybrid results with a vector component).
- Lexical and normalized RRF scores are never relabeled as vector similarity to
  satisfy a vector threshold.

Debug metadata exposes `retrieval_score_semantics`,
`top_base_retrieval_score`, `top_vector_similarity`, and
`top_adjusted_retrieval_score` so downstream consumers can interpret each value
correctly.

## Evaluation status

The current release evidence revalidated lexical retrieval offline on both
development and frozen holdout splits. See
[Evaluation Results](EVALUATION_RESULTS.md) for metrics and provenance.

Live release validation confirmed that the configured Qdrant collection is
green and contains 279 stored 1,536-dimensional cosine vectors. Vector and
hybrid runtime retrieval were exercised through deterministic unsupported API
requests, but full development/holdout benchmarks were not completed in the
final validation environment. Historical hybrid numbers
are not substituted: they predate the corrected supported-only schema-v2
methodology and are not current release evidence. Re-run both modes against the
same dataset and chunk hashes before comparing them with lexical results:

```bash
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split development --retrieval-mode vector --strict

.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split holdout --retrieval-mode hybrid --strict
```
