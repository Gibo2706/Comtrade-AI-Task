# Sample Answer

No sample answer was generated in this run because real LLM credentials were not configured in the workspace.

After setting `LLM_API_KEY` and `LLM_MODEL`, run:

```bash
python -m src.generation.answer "What should I do if I clicked a phishing link?" --debug --show-context --output data/answers/sample_answer.json
```

The generated JSON will include only citations actually used in the final answer body under `citations`, while `retrieval.selected_context_chunks` remains available for debug transparency. It will also include `timing` and `query_embedding_cache` diagnostics for latency analysis.
