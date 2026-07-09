# Evaluation Dataset

`questions.jsonl` contains deterministic evaluation questions for retrieval and answer quality.

Safe retrieval-only evaluation:

```bash
python -m src.evaluation.run_eval --mode retrieval
```

Answer evaluation calls the running API `/ask` endpoint and may consume LLM usage:

```bash
python -m src.evaluation.run_eval --mode answer --base-url http://localhost:8000 --limit 10
```

Unsupported questions use `expected_behavior: "refuse"` and should produce the standard insufficient-context answer.
