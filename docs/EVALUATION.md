# Evaluation

The evaluation framework uses `data/evaluation/questions.jsonl`.

Retrieval-only evaluation does not call the LLM:

```bash
python -m src.evaluation.run_eval --mode retrieval
```

Answer evaluation calls `/ask` on a running API and may consume LLM usage:

```bash
python -m src.evaluation.run_eval --mode answer --base-url http://localhost:8000 --limit 10
```

Reports:

- `data/evaluation/retrieval_eval_report.json`
- `data/evaluation/retrieval_eval_report.md`
- `data/evaluation/answer_eval_report.json`
- `data/evaluation/answer_eval_report.md`

Quality gates:

```bash
python -m src.evaluation.run_eval --mode retrieval --fail-under expected_source_hit_at_3=0.85
python -m src.evaluation.run_eval --mode retrieval --strict
```

Default gates are warnings unless `--strict` is used.

Retrieval-only caveat:

- Retrieval evaluation validates ranking and source coverage only. It cannot prove that unsupported questions bypass the LLM, return the standard no-answer text, or avoid source-card/citation leakage.
- Use answer evaluation for no-answer behavior. The answer metrics include `unsupported_refusal_accuracy` and `unsupported_citation_leakage_count` in addition to the existing refusal and citation metrics.
- Unsupported answer cases should be refused with empty `citations` and no `[1]`-style citation markers in the answer text.
