# Evaluation Methodology

The evaluator has two deliberately separate modes:

- **Retrieval evaluation** measures whether the expected source is ranked for a
  supported question. It runs without an LLM.
- **Answer evaluation** calls the running `/ask` API and checks the complete
  answer/refusal contract, including citations and whether unsupported questions
  bypassed the LLM.

Do not use retrieval metrics as evidence of answer correctness or refusal
quality. See [Evaluation Results](EVALUATION_RESULTS.md) for the current measured
release snapshot.

## Datasets and split policy

The canonical datasets are:

- [`questions_development.jsonl`](../data/evaluation/questions_development.jsonl):
  40 seen questions used during implementation and tuning (30 supported, 10
  unsupported).
- [`questions_holdout.jsonl`](../data/evaluation/questions_holdout.jsonl): 26
  frozen validation questions (13 supported, 13 unsupported).

The development split is not evidence of generalization because it is visible
to implementers. Treat the holdout as frozen: do not tune query rules, phrase
lists, ranking weights, thresholds, or expected labels after inspecting its
results. If holdout evidence influences implementation, version a new holdout
before making another generalization claim. This remains an internal benchmark,
not an independent or externally blinded evaluation.

[`questions.jsonl`](../data/evaluation/questions.jsonl) is retained only as a
legacy compatibility input. New release evidence must name a split explicitly.
The dataset loader also rejects duplicate IDs, malformed list fields, supported
questions without `expected_sources`, and refusal questions that define expected
sources or pages.

## Retrieval evaluation

Run the two offline lexical evaluations from the repository root:

```bash
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split development --retrieval-mode lexical --strict

.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split holdout --retrieval-mode lexical --strict
```

The evaluator retrieves `candidate_k=30`, applies deterministic post-ranking,
and retains `top_k=8` results by default. The holdout command currently writes
its reports and then exits with status `2` because its strict Hit@3 gate fails;
that non-zero exit is expected for the recorded snapshot.

Vector and hybrid runs use the same interface:

```bash
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split holdout --retrieval-mode vector

.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split holdout --retrieval-mode hybrid
```

Those modes require a reachable Qdrant collection and an operational embedding
provider. Their score meanings and dependencies are documented in
[Hybrid Retrieval](HYBRID_RETRIEVAL.md).

### Retrieval formulas and denominators

Let `S` be only the questions whose `expected_behavior` is `answer`, and let
`E(q)` be a question's expected source IDs.

- `supported_hit_at_k = (1 / |S|) * sum(1 if E(q) intersects results[0:k] else 0)`.
- `supported_mrr = (1 / |S|) * sum(1 / first_expected_source_rank)`, using `0`
  when no expected source is returned.
- `supported_expected_source_match_rate` uses the same supported denominator and
  checks all returned results (`top_k`, eight in the current reports).
- `supported_expected_page_match_rate` uses only supported questions with page
  labels. It is `null` when that denominator is empty.
- `internal_preference_rate` uses only supported procedural questions that expect
  an internal source. It passes when the first result is an expected internal
  source.
- Retrieval latency aggregates all evaluated questions. Timing is local-run
  evidence, not a production service-level objective.

Unsupported questions are excluded from Hit@K and MRR. Their non-empty retrieval
rate and score summaries are diagnostics: a retriever normally returns the best
available candidates even when the answerability layer should later refuse.
Whether refusal actually occurred belongs to answer evaluation.

### Score semantics

The evaluator records distinct score fields rather than calling every score a
vector similarity:

- Vector base score: Qdrant vector similarity.
- Lexical base score: BM25-style raw ranking score normalized by the best result
  for that query. The raw value remains available as `lexical_score`.
- Hybrid base score: reciprocal-rank-fusion score normalized by the best fused
  result for that query. Component and raw fusion values remain available as
  `vector_score`, `lexical_score`, and `rrf_score`.
- Adjusted score: base score plus deterministic post-ranking boosts and
  penalties.

Normalized lexical, normalized RRF, and adjusted scores are query-relative
ranking values. They are not calibrated probabilities and must not be presented
as confidence. A vector low-confidence diagnostic is emitted only when an actual
vector score exists; it is therefore `null` for lexical-only runs.

## Answer evaluation

Answer evaluation sends every question to `/ask` with `include_debug=true` and
the selected retrieval limits. It may make paid external LLM calls.

For a supported question, `supported_answer_accuracy` requires all of the
following: no refusal, a citation to an expected source, non-empty citations with
valid document/page metadata, all required terms, and no forbidden terms. This
is a deterministic contract rubric, not a semantic-correctness or human-quality
judgment.

For an unsupported question, the answer contract requires a refusal, no
citations, no citation markers such as `[1]`, required refusal text where
configured, no forbidden terms, and an LLM bypass. Key metrics include
`unsupported_answer_contract_accuracy`, `unsupported_llm_bypass_rate`,
`false_answer_rate`, and `unsupported_citation_leakage_rate`.

With an API running on loopback, reproduce full lexical answer evaluation with:

```bash
.venv/bin/python -m src.evaluation.run_eval \
  --mode answer --split development --retrieval-mode lexical \
  --base-url http://127.0.0.1:8000

.venv/bin/python -m src.evaluation.run_eval \
  --mode answer --split holdout --retrieval-mode lexical \
  --base-url http://127.0.0.1:8000
```

Use `--limit N` only for a smoke check; a limited run is not the release result.
The report records backend identity, model identifiers, dataset and chunk hashes,
retrieval parameters, and whether an external LLM was called.

### Conversational service-level regression

Conversational follow-up behavior is tested separately from the single-turn
development and holdout datasets. `tests/test_dialogue_followup_api.py` runs the
ASGI application with temporary SQLite storage and the production answer service,
while deterministic fake search and LLM providers make the assertions repeatable.
It covers the exact malware-detail continuation, contextual retrieval before
answerability, native role-based history, LLM-owned clarification/out-of-scope
modes, draft follow-through, citation ownership, and failed/cancelled-stream
state semantics. Separate tests cover 15-message compaction and summary/tail use.

These tests are service-contract evidence only. They are not a live browser or
bound-port API smoke test, do not measure a real model's answer quality, do not
call an external LLM, and do not produce an `answer_eval_<split>_report` artifact.
The retrieval-only development and holdout reports remain single-turn evidence;
dialogue state is absent from those rows.

### Serbian multilingual retrieval smoke

`data/evaluation/questions_serbian.jsonl` is a small 11-question supported-only
development set covering Serbian Latin, Serbian Cyrillic, phishing, malware, lost
devices, MFA, software, access, SLA, and data handling. The evaluation runner applies
the same bounded Serbian-to-English domain aliases used by the online answer service.

Its lexical, vector, and hybrid reports are useful implementation evidence for
cross-language retrieval over the English corpus; all three achieved
Hit@1/Hit@3/Hit@5/MRR `1.0000`. It is deliberately not called a Serbian holdout
benchmark: the vocabulary map and this dataset were developed together, there are
no refusal cases, and 11 questions cannot establish general language quality.

## Reports, provenance, and quality gates

Default report names include the split and retrieval mode:

- `retrieval_eval_<split>_<retrieval-mode>_report.{json,md}`
- `answer_eval_<split>_report.{json,md}`

Each schema-v2 report records the UTC timestamp, dataset path and SHA-256, chunk
corpus path and SHA-256, code revision, dirty-working-tree flag, evaluated count,
retrieval mode, limits, score semantics, and external dependency flags. Preserve
these fields when comparing runs; a metric without its provenance is not a
reproducible release claim.

The default retrieval gate is `supported_hit_at_3 >= 0.85`. Gates are warnings
unless `--strict` is supplied. Custom gates can be added with repeatable
`--fail-under metric=value` arguments:

```bash
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split holdout --retrieval-mode lexical \
  --fail-under supported_hit_at_5=0.90 --strict
```

Unknown, non-numeric, or unavailable gate metrics fail closed instead of being
silently ignored.

## Methodology correction

Older retrieval reporting mixed supported and refusal questions in source-ranking
denominators. A refusal question has no expected source, so counting it as a
retrieval miss confounds ranking quality with answerability behavior. Those
legacy values are contaminated and are not directly comparable with schema-v2
metrics.

Schema v2 corrects the methodology by using supported-only denominators for
Hit@K and MRR, retaining unsupported rows as explicitly named diagnostics, and
recording enough provenance to identify the evaluated split and corpus. The
split-specific reports are the canonical evidence; the unsuffixed
`retrieval_eval_report.{json,md}` files are exact byte-for-byte compatibility
mirrors of the development lexical artifacts, not an additional experiment.
