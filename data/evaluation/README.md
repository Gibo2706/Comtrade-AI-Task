# Evaluation Artifacts

- `questions_development.jsonl`: development set used for implementation feedback.
- `questions_holdout.jsonl`: distinct frozen internal release holdout.
- `questions.jsonl`: legacy-compatible copy of the development set.
- `retrieval_eval_*_report.{json,md}`: schema-v2 reports with supported-only
  ranking denominators and separate unsupported diagnostics.

The canonical lexical snapshot is:

| Split | Evaluated at (UTC) | Total | Supported | Unsupported | Hit@1 | Hit@3 | Hit@5 | MRR | Avg / p50 / p95 ms | Avg lexical ms | Gate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| Development | `2026-07-10T16:54:21Z` | 40 | 30 | 10 | 0.7333 | 0.9000 | 0.9000 | 0.8000 | 68 / 56 / 117 | 62 | pass (`>=0.85`) |
| Holdout | `2026-07-10T16:54:27Z` | 26 | 13 | 13 | 0.6154 | 0.7692 | 0.9231 | 0.7179 | 77 / 57 / 120 | 71 | fail (`0.7692 < 0.85`) |

Provenance SHA-256 values:

- Development dataset:
  `d073cc9867c255f14a9bd10c416e2f037949b50742c22586f46c02e7719b49e0`
- Holdout dataset:
  `78c242e9a1a653b200073afb1048cdc741376c5f344121f81ead7718f079b561`
- Evaluated chunk corpus:
  `ae80f2bb984477c5d670c867a157b30516231eac231c066965c50e0db92f5bb3`

`retrieval_eval_report.json` and `retrieval_eval_report.md` are exact
byte-for-byte compatibility mirrors of the development lexical report. They are
not another experiment and must not be counted as additional evidence.

Offline lexical evaluation:

```bash
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split development --retrieval-mode lexical --strict

.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split holdout --retrieval-mode lexical --strict
```

The current holdout command exits `2` because its configured Hit@3 gate fails;
the report is still written. This is an observed result, not a reason to lower
the threshold.

Answer evaluation calls a running API and may consume LLM usage:

```bash
.venv/bin/python -m src.evaluation.run_eval \
  --mode answer --split development --retrieval-mode lexical \
  --base-url http://localhost:8000 --strict
```

No real answer-evaluation report exists for this snapshot. Deterministic ASGI
service tests cover conversational follow-ups with temporary SQLite and fake
search/LLM providers, but they are not a live API run or real-model evaluation
and do not generate answer-evaluation artifacts. Do not create placeholder
success reports when required services are unavailable.

See [Evaluation methodology](../../docs/EVALUATION.md) and
[current results](../../docs/EVALUATION_RESULTS.md).
