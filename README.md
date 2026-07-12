# Comtrade Enterprise Knowledge Assistant

A release-oriented Retrieval-Augmented Generation (RAG) reference application for employee IT and security questions. It prepares a governed PDF knowledge base, supports lexical, vector, and hybrid retrieval, applies explainable post-ranking and answerability guardrails, generates grounded answers through an OpenAI-compatible provider, validates citations, and exposes the workflow through FastAPI and Streamlit.

Current release: **1.0.0**

![Architecture overview](docs/assets/architecture-overview.svg)

## What is implemented

- Deterministic PDF ingestion, cleaning, section detection, chunking, and metadata enrichment.
- A canonical `data/processed/chunks.jsonl` knowledge artifact.
- Local BM25-style lexical retrieval with a thread-safe, freshness-aware process cache.
- Qdrant cosine retrieval with metadata filters and an embedding query cache.
- Hybrid retrieval through Reciprocal Rank Fusion (RRF).
- Explainable, rule-based post-ranking; this is not a learned reranker.
- Context selection that distinguishes internal operational authority from public supporting guidance.
- Evidence-aware answerability checks and deterministic refusal before the LLM.
- OpenAI-compatible generation configured through `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL`.
- Citation-marker validation and final citation pruning.
- FastAPI JSON and Server-Sent Events (SSE) endpoints.
- Streamlit chat, browser-safe PDF source cards, feedback, explicit request creation, and bounded conversation memory.
- Server-owned, expiring dialogue state for narrow security-incident, software-request, and access-request follow-ups.
- SQLite persistence with atomic final-turn/state transitions, schema migrations, corrected development/holdout evaluation, offline CI, and release documentation.

The application does not implement production authentication, authorization, document ACLs, multi-tenancy, semantic citation entailment, a learned reranker, automatic tool execution, or production-scale asynchronous I/O.

## Verified knowledge-base facts

| Fact | Current artifact |
|---|---:|
| Documents | 14 |
| Public PDFs | 10 |
| Synthetic internal procedures | 4 |
| Extracted pages | 333 |
| Canonical chunks | 279 |
| Failed documents | 0 |
| Missing required metadata | 0 |
| Observed average chunk length | 3,229.75 characters |

The chunker uses a 1,800-character minimum flush threshold, a 3,500-character soft maximum, and 400 characters of overlap. These are algorithmic thresholds, not a claim of empirically optimal chunk size. See [Knowledge preparation](docs/KNOWLEDGE_PREPARATION.md).

## Quick start

### 1. Create the environment

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Configure the providers you intend to use. Keep real credentials only in `.env`:

```text
OPENAI_API_KEY=...          # default document/query embedding provider
LLM_BASE_URL=...            # any OpenAI-compatible chat endpoint
LLM_API_KEY=...
LLM_MODEL=...
```

The LLM path is provider-agnostic at the HTTP contract level. Do not hardcode a provider or model in application code.

### 2. Run the fully offline verification path

```bash
scripts/verify_offline.sh
```

This compiles `src`, `app`, and `tests`; runs the unit/integration suite with mocked external providers; and evaluates the development split through local lexical retrieval. It does not require Qdrant, embeddings, or a live LLM.

To inspect lexical retrieval directly:

```bash
.venv/bin/python -m src.retrieval.lexical_search \
  "How do I request Figma?" \
  --debug
```

### 3. Start optional vector infrastructure

Vector and hybrid modes require Qdrant plus an embedding provider:

```bash
docker compose up -d qdrant
curl -fsS http://localhost:6333/readyz
```

Indexing calls the configured embedding API and writes the Qdrant collection. Review the preflight output before running it:

```bash
.venv/bin/python -m src.vectorstore.indexer
```

`RECREATE_COLLECTION=false` is the safe example default. Set it to `true` only when an intentional full rebuild is required.

### 4. Run the API and UI

```bash
.venv/bin/python -m uvicorn src.api.app:app \
  --host 127.0.0.1 \
  --port 8000
```

In a second terminal:

```bash
API_BASE_URL=http://127.0.0.1:8000 \
  .venv/bin/python -m streamlit run app/streamlit_app.py
```

Health metadata includes the release version:

```bash
curl -s http://localhost:8000/health | python -m json.tool
```

For a local demo without Qdrant, set `RETRIEVAL_MODE=lexical` and submit requests with `"retrieval_mode":"lexical"`. Supported answers still require the configured LLM. Unsupported questions can be refused before the LLM call.

## Architecture

The offline boundary turns governed source files into citation-ready chunks and rebuildable indexes:

```text
PDFs + manifest
  → manifest validation
  → page extraction and cleaning
  → section detection and chunking
  → deterministic metadata enrichment
  → canonical chunks.jsonl
  → process-cached lexical index
  → embeddings + Qdrant vector index (optional external path)
```

The online boundary keeps conversation continuity separate from evidence and resolves
supported follow-ups before retrieval:

```text
Client → FastAPI → bounded history + expiring server-owned dialogue state
  → fresh domain check over the raw current message
  → allowlisted extraction of relevant user-reported facts
  → safe contextual retrieval query
  → lexical, vector, or hybrid retrieval
  → RRF for hybrid mode
  → deterministic post-ranking and context selection
  → answerability + score guardrails
      ↳ unsupported: refusal, no LLM, no citations
      ↳ supported but incomplete: deterministic clarification, no LLM, no citations
      ↳ supported and grounded: LLM → citation validation/pruning
  → atomic final-only turn/state persistence → final answer and source cards
```

Dialogue state controls only supported workflow continuity; it cannot grant access,
approve software, submit an incident report, or create a request. User-reported
alerts, filenames, actions, and request details remain untrusted facts. Conversation
turns and state are never citable knowledge and cannot make an unsupported policy
true. Full component responsibilities and failure boundaries are in
[Architecture](docs/ARCHITECTURE.md).

## Retrieval modes and score semantics

| Mode | Base score | Dependencies | Use |
|---|---|---|---|
| `lexical` | Per-query normalized BM25-style ranking score | Local `chunks.jsonl` | Exact terminology and offline operation |
| `vector` | Cosine vector similarity | Embedding API and Qdrant | Semantic paraphrases |
| `hybrid` | Per-query normalized RRF ranking score | Both paths | Rank fusion without mixing raw score scales |

`adjusted_score` is always the result of deterministic post-ranking. A normalized lexical or RRF score is not a calibrated confidence probability and must not be labelled as vector similarity. When a real vector similarity is present, it is retained separately as `vector_score`.

Examples:

```bash
# Local and offline
.venv/bin/python -m src.retrieval.lexical_search \
  "P1 stolen laptop MFA" --debug

# Requires embeddings and Qdrant
.venv/bin/python -m src.retrieval.semantic_search \
  "What should I do if my laptop was stolen?" --debug-ranking

# Requires embeddings and Qdrant; lexical branch remains local
.venv/bin/python -m src.retrieval.hybrid_search \
  "What should I do if my laptop was stolen?" --debug-ranking
```

The lexical index is built on first use, reused for unchanged chunk files, invalidated when file metadata changes, and protected from concurrent partial publication. Diagnostics distinguish a cold build, cache hit, and invalidation rebuild.

## Grounded generation and refusal

Run the CLI generation path with an explicit mode:

```bash
RETRIEVAL_MODE=lexical .venv/bin/python -m src.generation.answer \
  "How do I request Figma?"
```

The single-turn answer path and the contextual query produced for a valid follow-up
share the same retrieval-first answer path:

1. performs a fresh raw-message domain check before any intent inheritance;
2. classifies the safe retrieval query;
3. retrieves and post-ranks candidates;
4. selects bounded evidence;
5. checks raw/current scope, contextual topic alignment, authority, and retrieval scores;
6. produces a refusal, deterministic clarification, or grounded generation;
7. validates citation markers and exposes only final cited document sources.

Deterministic refusal returns the standard insufficient-information message, no citation markers, an empty citation list, and null LLM usage. The rules are intentionally explainable and inexpensive, but corpus-coupled heuristics remain a documented limitation.

Debug output distinguishes base retrieval score, optional vector similarity, raw lexical/RRF values, adjusted score, ranking reasons, selected/excluded chunks, answerability signals, cache state, and stage timing.

## API essentials

Ask synchronously:

```bash
curl -s -X POST http://localhost:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{
    "question":"What should I do if I clicked a phishing link?",
    "retrieval_mode":"lexical",
    "include_debug":true
  }' | python -m json.tool
```

Stream final answers:

```bash
curl -N -X POST http://localhost:8000/ask/stream \
  -H 'Content-Type: application/json' \
  -d '{
    "question":"What should I do if I clicked a phishing link?",
    "retrieval_mode":"lexical"
  }'
```

Production streaming emits retrieval/generation status and answer deltas, then an
authoritative `answer_final` and `done`. Active dialogue generation is buffered until
citation and post-generation validation, because extracted filenames and alert text
are untrusted data. Only final validated citations become persistent source cards.
A failed or cancelled stream does not persist conversation messages or advance/clear
dialogue state; failure events clear partial source state.

Create a conversation before supplying its ID to `/ask`:

```bash
curl -s -X POST http://localhost:8000/conversations \
  -H 'Content-Type: application/json' \
  -d '{"title":"Support chat"}'
```

Unknown conversation IDs are rejected instead of silently creating state. Recent
user/assistant turns are bounded, prior citation markers are stripped, and system
messages are not reused as history. A supported workflow opens only after a completed
assistant answer explicitly requests known fields. State is application-controlled,
limited to one or two expected continuation turns, time-expiring, and revisioned.
Every new raw message is checked independently for domain switches or control-state
injection before allowlisted fields are extracted. Successful finalization writes one
ask run, the original user message, the final assistant message, and the state
transition in one SQLite transaction with compare-and-swap revision protection.

Source endpoints are confined to manifest-listed PDFs and support browser-friendly `GET` and `HEAD`:

```bash
curl -I http://localhost:8000/sources/int_internal_security_escalation_matrix/pdf
curl -s http://localhost:8000/sources/int_internal_security_escalation_matrix/metadata \
  | python -m json.tool
```

The API also exposes explicit feedback, business-request, stats, and conversation endpoints. It never creates a business request merely because an LLM suggested one.

## Evaluation

Source-ranking metrics use only supported questions in their denominators. Unsupported questions cannot receive automatic Hit@K or reciprocal-rank credit; they are reported separately as diagnostics.

Real lexical results generated from the current tree:

| Split | Supported denominator | Unsupported diagnostics | Hit@1 | Hit@3 | Hit@5 | MRR | Gate |
|---|---:|---:|---:|---:|---:|---:|---|
| Development | 30 | 10 | 0.7333 | 0.9000 | 0.9000 | 0.8000 | pass |
| Holdout | 13 | 13 | 0.6154 | 0.7692 | 0.9231 | 0.7179 | fail: Hit@3 &lt; 0.85 |

The holdout failure is retained as evidence, not hidden by changing the threshold. Live validation subsequently confirmed a healthy Qdrant collection with 279 stored 1,536-dimensional cosine vectors and exercised lexical, vector, and hybrid retrieval through deterministic unsupported requests. Full development/holdout vector and hybrid evaluations were not completed in the final validation environment, so no split-level metrics are inferred from those smokes. No answer-evaluation artifact is claimed: the isolated API and real Chrome startup were healthy, but supported external-LLM generation and the complete browser interaction matrix were not completed.

Reproduce retrieval reports:

```bash
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split development --retrieval-mode lexical --strict

.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split holdout --retrieval-mode lexical --strict
```

The second command intentionally exits `2` while still writing the report when the current gate fails. For a real answer evaluation:

```bash
.venv/bin/python -m src.evaluation.run_eval \
  --mode answer \
  --split development \
  --retrieval-mode lexical \
  --base-url http://localhost:8000 \
  --strict
```

Reports include dataset identity and SHA-256, full/evaluated counts, code revision and dirty state, corpus identity scope, retrieval configuration, score semantics, external-dependency flags, denominators, latency, per-question evidence, quality gates, and—when answer mode runs—failed question IDs and failure reasons.

See [Evaluation methodology](docs/EVALUATION.md) and [Evaluation results](docs/EVALUATION_RESULTS.md).

## Ingestion and indexing operations

The tracked processed artifacts are already present. Regeneration is an explicit operation:

```bash
# Offline, rewrites processed artifacts
.venv/bin/python -m src.ingestion.pipeline

# Offline, preserves chunk identity/text while enriching metadata
.venv/bin/python -m src.ingestion.enrich_chunks

# External/cost-bearing, writes Qdrant and index reports
.venv/bin/python -m src.vectorstore.indexer
```

Fail a release check if ingestion reports any failed document. Qdrant is a rebuildable index; `chunks.jsonl` remains the source of truth. Do not treat an old indexing report as proof that a live Qdrant collection is available.

## Verification and CI

Local commands:

```bash
API_DATABASE_PATH=/tmp/comtrade-tests.sqlite \
  .venv/bin/python -m pytest -q

PYTHONPYCACHEPREFIX=/tmp/comtrade-pycache \
  .venv/bin/python -m compileall -q src app tests

git diff --check
```

The GitHub Actions workflow performs dependency installation, compile validation, the offline test suite, the development lexical gate, and patch-format validation without API keys or a live LLM. It follows the standard GitHub Actions Python setup pattern.

Runtime SQLite files and sidecars are ignored by `.gitignore`. Treat them as local application state: never commit conversations, feedback, requests, or personal data. Migrations create a fresh schema on application startup.

## Documentation

| Document | Purpose |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Boundaries, components, data flow, trust, failure behavior, and non-goals |
| [Knowledge preparation](docs/KNOWLEDGE_PREPARATION.md) | Source governance, extraction, chunking, enrichment, and artifact facts |
| [Hybrid retrieval](docs/HYBRID_RETRIEVAL.md) | Vector/lexical/RRF behavior and score semantics |
| [Conversation memory](docs/CONVERSATION_MEMORY.md) | Bounded history, expiring server-owned workflow state, and the non-citable-memory contract |
| [Evaluation methodology](docs/EVALUATION.md) | Datasets, formulas, quality gates, and reproducibility |
| [Evaluation results](docs/EVALUATION_RESULTS.md) | Current real metrics, failures, and external-service status |
| [Demo script](docs/DEMO_SCRIPT.md) | Timed walkthrough and fallback paths |
| [Defense guide](docs/DEFENSE_GUIDE.md) | Code anchors, design rationale, limitations, and interview questions |
| [Submission checklist](docs/SUBMISSION_CHECKLIST.md) | Offline/live verification and integrity gates |

Canonical Mermaid sources live in `docs/diagrams/`; the presentation overview is `docs/assets/architecture-overview.svg`.

## Known limitations

- The corpus is small and curated; all four internal procedures are synthetic.
- Deterministic intent, post-ranking, context, and answerability rules are explainable but corpus-coupled.
- The holdout set has been inspected during release review and should be treated as frozen/seen, not a permanently blind benchmark.
- The lexical index is per process and appropriate for this 279-chunk demo, not a large multi-worker corpus.
- API routes currently call synchronous retrieval, LLM, and SQLite code; long external calls can block an event loop worker.
- SQLite is local demo persistence, not a high-concurrency production store.
- Dialogue continuity is deterministic, allowlisted, and limited to the implemented security, software, and access workflows; it is not general semantic memory.
- There is no authentication, tenant isolation, document ACL enforcement, encryption policy, or PII lifecycle.
- Citation validation proves marker/source identity and page metadata, not that every claim is semantically entailed.
- Qdrant and external model availability remain operational dependencies for vector/hybrid and supported answers.
- Index updates are manual; production would need versioned incremental ingestion, deletion handling, consistency checks, and atomic cutover.

These constraints are deliberate and documented so the demo does not imply production guarantees it does not provide.
