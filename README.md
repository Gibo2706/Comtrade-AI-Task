# Comtrade AI Task

This repository contains the prepared raw knowledge base, ingestion pipeline, vector indexing layer, tuned retrieval CLIs, hybrid retrieval, CLI-based RAG answer generator, FastAPI backend, Streamlit demo UI, SQLite conversation memory, and deterministic evaluation framework for the Comtrade AI task.

The retrieval flow can run vector, lexical, or hybrid mode. Hybrid mode embeds a query with OpenAI, retrieves vector candidates from Qdrant, runs local BM25-style lexical retrieval over `data/processed/chunks.jsonl`, fuses rankings with Reciprocal Rank Fusion, applies transparent deterministic post-ranking, and returns citation-ready chunks. The generation flow then builds a grounded context from those chunks, calls an OpenAI-compatible LLM provider, validates citation markers, and prints an answer with sources.

It intentionally does not implement multi-user authentication, production deployment, external paid reranking, LLM-as-judge evaluation by default, or automatic LLM tool-calling. Business requests are created only through an explicit API/UI action.

## Setup

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set:

```text
OPENAI_API_KEY=your_openai_api_key_for_embeddings_here
LLM_API_KEY=your_llm_api_key_here
LLM_MODEL=your_model_here
```

`LLM_BASE_URL` defaults to `https://api.openai.com/v1`, but any OpenAI-compatible provider can be used by changing `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL`.

True streaming is enabled by default:

```text
LLM_STREAMING_ENABLED=true
LLM_STREAM_INCLUDE_USAGE=true
LLM_STREAM_FALLBACK_TO_NON_STREAMING=false
```

## Run Ingestion

```bash
python -m src.ingestion.pipeline
```

Outputs are written to:

```text
data/processed/
  chunks.jsonl
  ingestion_report.json
  ingestion_report.md
  sample_chunks.md
```

## Run Metadata Enrichment

```bash
python -m src.ingestion.enrich_chunks
```

This deterministic enrichment pass reads `data/processed/chunks.jsonl`, creates `data/processed/chunks.backup_before_subtopic_enrichment.jsonl` if needed, fills metadata such as `subtopic`, `chunk_type`, and `retrieval_priority`, then writes:

```text
data/processed/
  enrichment_report.json
  enrichment_report.md
```

It does not call an LLM and does not change chunk text, `chunk_id`, hashes, page ranges, or document identity. After enrichment, re-run indexing so Qdrant receives the updated payload metadata:

```bash
python -m src.vectorstore.indexer
```

## Run Qdrant

```bash
docker compose up -d qdrant
```

Qdrant is exposed at `http://localhost:6333` and stores data in the persistent Docker volume `qdrant_storage`.

## Run Indexing

```bash
python -m src.vectorstore.indexer
```

Outputs are written to:

```text
data/index/
  indexing_report.json
  indexing_report.md
```

The indexer prints a preflight summary before calling OpenAI, including chunk count, approximate total characters, embedding model, batch size, Qdrant URL, collection name, and whether the collection will be recreated.

## Run Semantic Search

```bash
python -m src.retrieval.semantic_search "What should I do if I clicked a phishing link?"
```

By default, search retrieves 30 Qdrant candidates and returns the final top 8 after deterministic post-ranking. Disable this tuning with `--no-post-ranking`, or inspect score changes with `--debug-ranking`.

Example smoke test queries:

```bash
python -m src.retrieval.semantic_search "What should I do if I clicked a phishing link?"
python -m src.retrieval.semantic_search "How do I request non-standard software?"
python -m src.retrieval.semantic_search "Who approves admin access to production systems?"
python -m src.retrieval.semantic_search "What are P1 and P2 incidents?"
python -m src.retrieval.semantic_search "What should I do if my laptop is stolen?"
python -m src.retrieval.semantic_search "How is confidential data classified?"
python -m src.retrieval.semantic_search "What should I do if I lost my MFA device?"
```

Supported filters:

```bash
python -m src.retrieval.semantic_search "phishing reporting" --topic phishing
python -m src.retrieval.semantic_search "admin access" --department "Security Operations"
python -m src.retrieval.semantic_search "laptop stolen" --confidentiality Internal
python -m src.retrieval.semantic_search "software request" --source-type internal_pdf
python -m src.retrieval.semantic_search "incident response" --authority-rank-lte 2
```

Search results include rank, adjusted score, original vector score, chunk ID, document ID, title, source, section, page range, topic, confidentiality, authority rank, and a text preview. With `--debug-ranking`, results also include ranking reasons such as `internal_procedure_boost`, `topic_match_boost`, `front_matter_penalty`, and `official_guidance_supporting_boost`.

With `--debug-ranking`, semantic search also prints latency and query embedding cache diagnostics:

```text
query_embedding_cache_hit: true/false
query_embedding_cache_path: data/cache/query_embeddings.sqlite
query_embedding_cache_key: <sha256>
Timing:
embedding_ms: ...
qdrant_search_ms: ...
post_ranking_ms: ...
total_ms: ...
```

## Run Lexical And Hybrid Search

Lexical search is local and does not call OpenAI or Qdrant:

```bash
python -m src.retrieval.lexical_search "P1 stolen laptop MFA" --debug
```

Hybrid search combines vector candidates and lexical candidates with RRF:

```bash
python -m src.retrieval.hybrid_search "What should I do if my laptop was stolen?" --debug-ranking
```

Useful configuration:

```text
RETRIEVAL_MODE=hybrid
HYBRID_VECTOR_TOP_K=30
HYBRID_LEXICAL_TOP_K=30
HYBRID_RRF_K=60
HYBRID_ENABLE_LEXICAL=true
```

API and Streamlit default to `hybrid`. The semantic search CLI remains available for vector/post-ranked retrieval.

## Run Retrieval Smoke Tests

```bash
python -m src.retrieval.smoke_tests
```

Outputs are written to:

```text
data/retrieval/
  smoke_test_report.json
  smoke_test_report.md
```

## Run RAG Answer Generation

```bash
python -m src.generation.answer "What should I do if I clicked a phishing link?"
```

Sample answer-generation queries:

```bash
python -m src.generation.answer "What should I do if I clicked a phishing link?"
python -m src.generation.answer "How do I request non-standard software?"
python -m src.generation.answer "Who approves admin access to production systems?"
python -m src.generation.answer "What are P1 and P2 incidents?"
python -m src.generation.answer "How is confidential data classified?"
python -m src.generation.answer "What is the company car policy?"
python -m src.generation.answer "What should I do if I clicked a phishing link?" --debug --show-context
```

Useful options:

```bash
python -m src.generation.answer "How do I request non-standard software?" --json
python -m src.generation.answer "What should I do if I clicked a phishing link?" --output data/answers/sample_answer.json
python -m src.generation.answer "What should I do if I clicked a phishing link?" --no-post-ranking
```

If `LLM_API_KEY` or `LLM_MODEL` is missing when generation needs an LLM call, the CLI fails with a clear configuration error. Unit tests do not call a real LLM by default.

Phase 3.1 answer polish:

- The normal `Sources:` section lists only citation IDs that appear in the final answer body, preserving first-appearance order.
- If generation is refused because the retrieved context is insufficient, normal output prints `Sources: No sufficient sources found.` instead of showing unrelated nearest chunks as supporting sources.
- Unsupported business-domain questions, such as fleet, travel reimbursement, cafeteria, pets, commission, vacation, parking, payroll, building-hours, or office-furniture procurement questions, are refused deterministically before the LLM is called. These refusals return the standard insufficient-context answer, no `[1]` markers, and an empty `citations` list.
- `--debug` still exposes selected, excluded, and nearest retrieved chunks, plus `used_citation_ids` and `unused_context_citation_ids`.
- Debug output includes answerability metadata such as `answerability_supported`, `answerability_reason`, `answerability_query_domain_terms`, retrieved topics/subtopics, top source titles, and evidence overlap terms.
- JSON output keeps `retrieval.selected_context_chunks` for transparency, while top-level `citations` contains only the sources actually used in the answer. Refused answers return an empty `citations` list.
- Context selection prefers a strong internal source first, then topic-matched supporting public/reference sources when relevant. For P1/P2 or service desk SLA questions, the Internal IT Service Catalog is preferred as primary context and the EU OOTS Service Desk SLA is preferred over generic NIST incident-response context when available.
- Lost or stolen company devices, laptops, phones, mobiles, and tablets are classified as `security_incident` intent and prefer internal security escalation context.

Phase 3.2 latency and cache diagnostics:

- Answer debug output now includes a `Timing:` section with `embedding_ms`, `qdrant_search_ms`, `retrieval_total_ms`, `post_ranking_ms`, `context_builder_ms`, `guardrail_ms`, `llm_ms`, `citation_validation_ms`, `output_formatting_ms`, and `total_ms`.
- JSON answer output includes the same timing dictionary and `query_embedding_cache` metadata.
- Repeated semantic search and answer calls can reuse cached query embeddings from SQLite, avoiding repeated OpenAI embedding calls for identical query/model/dimension combinations.
- Optional concise answer mode is controlled by `RAG_CONCISE_ANSWERS`, `RAG_MAX_PROCEDURE_STEPS`, `--concise`, and `--no-concise`.

Phase 3.2.1 output cleanup:

- Generated answer text is passed through a conservative cleanup step before CLI output, JSON output, API response, or persisted streaming answer storage.
- The cleanup fixes known PDF extraction artifacts such as `ticketor`, `notapprove`, `available.If`, `linkclicked`, `stopusing`, and missing comma spacing.
- Cleanup is applied only to generated answers. It does not alter retrieved context, debug chunk text, source lines, URLs, file paths, chunk IDs, or raw documents.

## Run FastAPI Backend

Start Qdrant:

```bash
docker compose up -d qdrant
```

Ensure the index exists:

```bash
python -m src.vectorstore.indexer
```

Run the API:

```bash
uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --reload
```

Health:

```bash
curl -s http://localhost:8000/health | python -m json.tool
```

Ask:

```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{
    "question":"What should I do if I clicked a phishing link?",
    "retrieval_mode":"hybrid",
    "filters":{"confidentiality":"Internal"},
    "include_debug":true
  }'
```

Streaming:

```bash
curl -N -X POST http://localhost:8000/ask/stream \
  -H "Content-Type: application/json" \
  -d '{"question":"What should I do if I clicked a phishing link?","include_debug":false}'
```

Count streamed answer deltas:

```bash
curl -N -X POST http://localhost:8000/ask/stream \
  -H "Content-Type: application/json" \
  -d '{"question":"What should I do if I clicked a phishing link?"}' \
  > /tmp/stream.out
grep -c "event: answer_delta" /tmp/stream.out
```

Feedback:

```bash
curl -X POST http://localhost:8000/feedback \
  -H "Content-Type: application/json" \
  -d '{"ask_run_id":"ASK_RUN_ID","rating":"up","comment":"Helpful answer with good citations."}'
```

Create a business request:

```bash
curl -X POST http://localhost:8000/requests \
  -H "Content-Type: application/json" \
  -d '{
    "request_type":"software",
    "requester_name":"Bogdan",
    "requester_email":"bogdan@example.com",
    "title":"Request non-standard software: Figma",
    "description":"Need Figma for UI design prototype work.",
    "priority":"normal",
    "metadata":{"software_name":"Figma","business_justification":"UI prototype work"}
  }'
```

Fetch a business request:

```bash
curl http://localhost:8000/requests/REQUEST_ID
```

Stats:

```bash
curl http://localhost:8000/stats
```

Conversation memory:

```bash
CONVERSATION_ID=$(curl -s -X POST http://localhost:8000/conversations \
  -H "Content-Type: application/json" \
  -d '{"title":"Support chat"}' | python -c "import sys,json; print(json.load(sys.stdin)['id'])")

curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d "{\"conversation_id\":\"$CONVERSATION_ID\",\"question\":\"I lost my laptop.\"}"

curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d "{\"conversation_id\":\"$CONVERSATION_ID\",\"question\":\"What if it had customer data?\"}"

curl http://localhost:8000/conversations/$CONVERSATION_ID/messages
```

Source PDF serving:

```bash
curl -I http://localhost:8000/sources/int_internal_security_escalation_matrix/pdf
curl -L -o /tmp/internal_security_escalation_matrix.pdf http://localhost:8000/sources/int_internal_security_escalation_matrix/pdf
curl -s http://localhost:8000/sources/int_internal_security_escalation_matrix/metadata | python -m json.tool
```

API smoke test:

```bash
python -m src.api.smoke_test --base-url http://localhost:8000
python -m src.api.smoke_test --base-url http://localhost:8000 --skip-llm
scripts/api_smoke.sh --skip-llm
```

The API persists ask runs, answers, citations, timings, guardrail status, feedback, and business requests in SQLite at `API_DATABASE_PATH` (`data/app/app.sqlite` by default). Missing directories are created automatically.

When `conversation_id` is provided and `CONVERSATION_MEMORY_ENABLED=true`, the API stores user and assistant messages and includes recent turns in the LLM prompt only for resolving follow-ups. Conversation memory is explicitly not a source of policy truth and is never cited; citations still come only from retrieved document chunks.

`/ask/stream` uses Server-Sent Events. It emits `status`, `sources`, multiple `answer_delta` events while the LLM is generating, `answer_final`, and `done`. The non-streaming `/ask` endpoint and CLI generation path remain available.

`/sources/{doc_id}/pdf` supports `GET` and `HEAD`, serves PDFs inline with `application/pdf`, and only serves files listed in `data/raw/manifest.json` from `data/raw/public/` or `data/raw/internal/`. It does not serve arbitrary local files. `/sources/{doc_id}/metadata` returns source metadata and a browser-friendly `pdf_url`. Some browsers may still download PDFs depending on local PDF viewer settings.

The request endpoint is intentionally explicit: `/requests` stores software, access, security incident, hardware, and general IT requests in SQLite. The LLM does not automatically create requests yet.

## Run Streamlit UI

Start the FastAPI backend first, then run:

```bash
streamlit run app/streamlit_app.py
```

The UI calls only the FastAPI endpoints:

- `POST /ask/stream`
- `POST /conversations`
- `POST /feedback`
- `POST /requests`
- `GET /health`
- `GET /stats`

It does not call Qdrant, OpenAI, the generation service, or SQLite repositories directly.

The sidebar exposes retrieval mode, collapsed advanced metadata filters, the active conversation ID, a new conversation button, and local chat clearing. Source cards in the UI open backend-served PDFs through `/sources/{doc_id}/pdf`, not `local://` manifest links. During streaming, preliminary source events may include extra selected context, but final source cards are replaced with the final pruned citations actually used in the answer. Feedback controls render under each assistant answer that has an `ask_run_id`, before the optional request creation expander.

## Run Evaluation

Retrieval-only evaluation does not call the LLM:

```bash
python -m src.evaluation.run_eval --mode retrieval
python -m src.evaluation.run_eval --mode retrieval --retrieval-mode lexical
```

It writes:

```text
data/evaluation/retrieval_eval_report.json
data/evaluation/retrieval_eval_report.md
```

Answer evaluation calls `/ask` on a running API and may consume LLM usage:

```bash
python -m src.evaluation.run_eval --mode answer --base-url http://localhost:8000 --limit 10
```

It writes `answer_eval_report.json` and `answer_eval_report.md`. Use `--fail-under metric=value` to add a quality gate and `--strict` to exit non-zero when a configured gate fails.

## Design Notes

Qdrant is used because this assistant needs vector search plus metadata payloads and filtering. OpenAI embeddings are used for better retrieval quality and simpler setup than local models. `text-embedding-3-small` is the default because it is cost-effective and sufficient for this small 279-chunk dataset.

`data/processed/chunks.jsonl` remains the canonical processed knowledge base. Qdrant is a rebuildable retrieval index. The full chunk metadata is stored as payload so answer generation can include page-level citations.

Pure vector search was not enough for employee action questions because public guidance could outrank internal procedures. The retrieval layer now uses deterministic post-ranking with authority-aware boosts, topic boosts, internal-procedure preferences, and front matter/resource-list penalties. Internal documents are preferred for employee actions, approvals, requests, and incident procedures. Public NIST/CISA and other official documents remain useful as supporting references.

Hybrid retrieval adds local BM25-style keyword sensitivity and RRF fusion without introducing a paid reranker or changing ingestion. This is not LLM reranking. It is local, explainable retrieval tuning that keeps the existing Qdrant index and `chunks.jsonl` unchanged.

Retrieval and generation are separated. Page-level citation metadata comes from ingestion and is carried through Qdrant payloads into the generated answer. The answer generator uses only retrieved chunks, validates that `[1]`-style citation markers refer to selected context, and refuses when the available knowledge base is insufficient. Internal company documents are preferred for procedural, approval, request, and security-incident questions; public documents are used as supporting references.

The pre-generation guardrail also checks answerability after retrieval and context selection. If the question is outside the assistant's supported IT/security/software/access/service-desk knowledge domain, the LLM is bypassed and no source cards are returned. This prevents unrelated but semantically nearby retrieval hits from being presented as evidence.

Some public PDF section titles may be imperfect because they come from PDF text extraction and best-effort heading detection. Page-level citations remain the reliable citation boundary.

For this small 279-chunk dataset, local Qdrant search is unlikely to dominate latency. The most likely latency sources are the external query embedding API call, the external LLM call, completion length, and context size. Use debug timing to confirm rather than guessing.

Recommended latency debugging settings:

```text
RAG_MAX_CHUNKS=3 or 4
RAG_CONTEXT_MAX_CHARS=7000-9000
LLM_MAX_TOKENS=1800-3000
```

The query embedding cache only stores query embeddings. It is not used for document/chunk indexing.

## Run Tests

```bash
.venv/bin/python -m pytest
.venv/bin/python -m compileall src tests
```
