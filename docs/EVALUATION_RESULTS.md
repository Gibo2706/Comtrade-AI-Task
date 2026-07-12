# Evaluation Results

## Release snapshot

This page reports only real schema-v2 artifacts generated during the recorded
release run. The reports identify a dirty working tree at their evaluation
timestamps, so their embedded provenance and hashes—not the revision alone—are
the source of truth. The measured retrieval mode is **offline lexical**: it
required neither Qdrant, external embeddings, nor an LLM. The two canonical
artifacts are:

- [Development lexical report (JSON)](../data/evaluation/retrieval_eval_development_lexical_report.json)
  and [human-readable report](../data/evaluation/retrieval_eval_development_lexical_report.md)
- [Holdout lexical report (JSON)](../data/evaluation/retrieval_eval_holdout_lexical_report.json)
  and [human-readable report](../data/evaluation/retrieval_eval_holdout_lexical_report.md)

The unsuffixed `retrieval_eval_report.{json,md}` files are exact compatibility
mirrors of the development lexical report. Byte-for-byte comparison confirms
that they do not represent a third run, a different retrieval mode, or additional
experimental evidence.

Both runs used `top_k=8`, `candidate_k=30`, deterministic post-ranking, revision
`b1ed1174ade3`, and a dirty working tree. The dirty flag matters: the revision
alone does not identify the evaluated code, so the report artifacts and hashes
must remain with the submission.

## Retrieval quality

Hit@K and MRR use **supported questions only**. Unsupported questions are a
separate diagnostic denominator and never count as source-ranking misses.

| Metric | Development | Frozen holdout |
| --- | ---: | ---: |
| Total questions | 40 | 26 |
| Supported denominator | 30 | 13 |
| Unsupported diagnostic denominator | 10 | 13 |
| Supported Hit@1 | 0.7333 | 0.6154 |
| Supported Hit@3 | 0.9000 | 0.7692 |
| Supported Hit@5 | 0.9000 | 0.9231 |
| Supported MRR | 0.8000 | 0.7179 |
| Supported expected-source match within top 8 | 0.9000 | 0.9231 |
| Internal preference rate | 0.8095 | 0.5000 |

The default strict gate is `supported_hit_at_3 >= 0.85`. Development passed at
`0.9000`. Holdout failed at `0.7692`, a gap of `0.0808` below the threshold. The
failure is preserved as a release finding rather than hidden by retuning on the
holdout.

Holdout Hit@5 (`0.9231`) is materially higher than Hit@3 (`0.7692`). In this
small internal benchmark, lexical search often finds the expected source but
does not consistently rank it in the first three positions. That supports a
ranking-improvement hypothesis; it does not prove an answer-quality outcome.

## Unsupported retrieval diagnostics

| Diagnostic | Development | Frozen holdout |
| --- | ---: | ---: |
| Non-empty retrieval rate | 1.0000 | 1.0000 |
| Average top normalized lexical score | 1.0000 | 1.0000 |
| Average top adjusted score | 0.9861 | 1.0204 |
| Questions with a vector score | 0 | 0 |
| Average top vector similarity | n/a | n/a |
| Low-confidence vector rate | n/a | n/a |

A non-empty candidate list is normal for a ranker and is not a false answer.
The answerability and guardrail layers decide whether the API refuses. The top
normalized lexical score is always relative to each query, so `1.0000` is not a
confidence probability. Vector diagnostics are intentionally unavailable rather
than being calculated from lexical or adjusted values.

No supported question in either dataset currently has an `expected_pages`
label. Consequently, `supported_expected_page_match_rate` is `null`, with an
explicit denominator of zero; it is not a perfect page-match result.

## Timing

These timings describe this local offline run and are not a service-level claim.

| Metric (milliseconds) | Development | Frozen holdout |
| --- | ---: | ---: |
| Average retrieval latency | 68 | 77 |
| p50 retrieval latency | 56 | 57 |
| p95 retrieval latency | 117 | 120 |
| Average lexical stage | 62 | 71 |

The first query includes lexical-index construction; subsequent queries reuse
the process cache. Latency comparisons therefore depend on process lifetime,
hardware, file cache state, and dataset order.

## Provenance

| Field | Development | Frozen holdout |
| --- | --- | --- |
| Evaluated at (UTC) | `2026-07-10T16:54:21Z` | `2026-07-10T16:54:27Z` |
| Dataset | `data/evaluation/questions_development.jsonl` | `data/evaluation/questions_holdout.jsonl` |
| Dataset SHA-256 | `d073cc9867c255f14a9bd10c416e2f037949b50742c22586f46c02e7719b49e0` | `78c242e9a1a653b200073afb1048cdc741376c5f344121f81ead7718f079b561` |
| Dataset size | 40 | 26 |
| Evaluated size | 40 | 26 |
| Chunk corpus | `data/processed/chunks.jsonl` | `data/processed/chunks.jsonl` |
| Chunk SHA-256 | `ae80f2bb984477c5d670c867a157b30516231eac231c066965c50e0db92f5bb3` | `ae80f2bb984477c5d670c867a157b30516231eac231c066965c50e0db92f5bb3` |
| Base score semantics | normalized lexical ranking score | normalized lexical ranking score |
| Adjusted score semantics | deterministic post-ranking score | deterministic post-ranking score |

The development set was visible during implementation. The holdout is frozen
for this snapshot, but it is still an internal, author-created split rather than
an external blinded benchmark. Its 13 supported questions also make every miss
large (approximately 0.0769 of the rate), so avoid over-interpreting small
differences.

## Live infrastructure and API status

Live validation after the offline reports confirmed a green Qdrant collection
with 279 stored 1,536-dimensional cosine vectors, valid sample citation payloads,
and no need to reindex. An isolated loopback API reported release `1.0.0` with
Qdrant and temporary SQLite health `ok`. Lexical, vector, and hybrid unsupported
requests returned the deterministic refusal with zero citations and
`llm_ms=0`; the lexical refusal stream emitted authoritative empty citations in
`answer_final` and `done`. Source metadata plus PDF `HEAD` and `GET` returned
HTTP 200 with inline `application/pdf`.

These are runtime and contract smokes, not development/holdout vector or hybrid
quality metrics. The four split evaluations were not completed in the final
validation environment, and no report was created for them.

## Answer-evaluation status

No answer-evaluation report is claimed for this snapshot. The isolated loopback
API started successfully, but supported external-LLM generation was not completed
in the final validation environment. Fabricated answers or inferred pass rates
were not substituted. A
real Chrome startup scenario passed after making `API_BASE_URL` environment
configurable: the UI loaded the intended isolated API directly, showed healthy
dependency state, exposed usable lexical/new-conversation controls, and recorded
no severe console or functional HTTP errors. The subsequent supported Figma
browser scenario was not completed, so no generated answer, source-card click,
or feedback result is claimed.

Deterministic service-level regression coverage does exercise the exact two-turn
malware continuation through the ASGI application, temporary SQLite storage, and
the production answer service. It verifies pre-retrieval dialogue resolution,
contextual retrieval, grounded security citations, state transitions, strict
domain switches, and failed/cancelled-stream persistence using controlled fake
search and LLM providers. This is automated contract evidence, not a live browser
or bound-port smoke test, not evidence from a real external LLM, and not an
answer-evaluation report. See `tests/test_dialogue_followup_api.py`.

Reproduce the full answer run in two terminals after configuring a real
OpenAI-compatible LLM:

```bash
# Terminal 1: isolate evaluation persistence from the repository database.
API_DATABASE_PATH=/tmp/comtrade-answer-eval.sqlite \
RETRIEVAL_MODE=lexical \
.venv/bin/uvicorn src.api.app:app --host 127.0.0.1 --port 8000
```

```bash
# Terminal 2: do not add --limit to a release run.
.venv/bin/python -m src.evaluation.run_eval \
  --mode answer --split development --retrieval-mode lexical \
  --base-url http://127.0.0.1:8000

.venv/bin/python -m src.evaluation.run_eval \
  --mode answer --split holdout --retrieval-mode lexical \
  --base-url http://127.0.0.1:8000
```

These commands may consume external LLM usage. Expected output paths are
`data/evaluation/answer_eval_development_report.{json,md}` and
`data/evaluation/answer_eval_holdout_report.{json,md}`. Review backend identity,
model identifiers, failed question IDs, LLM bypass, citation leakage, and strict
gate status before promoting the reports.

## Vector and hybrid status

Vector and hybrid retrieval require Qdrant plus the configured embedding
provider. Live validation confirmed the Qdrant collection and limited runtime
paths, but the split-level modes were not evaluated against the current datasets,
corpus hash, and code. No historical vector/hybrid number is presented as current
evidence.

## Why older numbers are not compared

The earlier methodology mixed supported and unsupported questions in retrieval
denominators. Unsupported prompts intentionally have no expected source, so that
calculation conflated ranking misses with refusal cases. It also did not provide
the same split and score-semantics provenance. Schema v2 fixes the denominator,
keeps unsupported signals diagnostic-only, and records hashes and runtime
requirements. The old contaminated numbers are therefore not an apples-to-apples
baseline and should not be used to claim an improvement or regression.

For definitions and exact commands, see [Evaluation Methodology](EVALUATION.md).
