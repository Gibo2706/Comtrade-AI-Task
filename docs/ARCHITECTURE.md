# Architecture

## Purpose and scope

The Enterprise Knowledge Assistant is a retrieval-augmented generation (RAG) demo for enterprise IT and security questions. It combines a curated PDF corpus, deterministic retrieval and context selection, answerability and citation guardrails, an OpenAI-compatible language-model adapter, a FastAPI API, and a Streamlit client.

The system is designed to demonstrate grounded answers, explicit refusals, source traceability, and evaluation evidence. It is not a production knowledge-governance or authorization platform.

The canonical diagrams are:

- [`diagrams/system-components.mmd`](diagrams/system-components.mmd)
- [`diagrams/offline-knowledge-pipeline.mmd`](diagrams/offline-knowledge-pipeline.mmd)
- [`diagrams/online-rag-request-flow.mmd`](diagrams/online-rag-request-flow.mmd)

## System boundaries

The repository has two deliberately separate execution paths:

1. **Offline knowledge preparation** validates the manifest and PDFs, extracts and cleans page text, detects sections, creates metadata-rich chunks, enriches those chunks, and optionally embeds and indexes them in Qdrant.
2. **Online question answering** accepts a question, retrieves already-prepared chunks, selects bounded context, applies guardrails, optionally calls the language model, validates citations, returns the final answer, and records operational data in SQLite.

The online path never ingests or rewrites the corpus. The offline path does not answer user questions.

## Component view

| Component | Responsibility | State or dependency |
| --- | --- | --- |
| Streamlit client (`app/`) | Chat UI, SSE consumption, final source cards, feedback, and request forms | Calls the FastAPI service over HTTP |
| FastAPI service (`src/api/`) | Request validation, API lifecycle, conversations, answers, source serving, feedback, requests, statistics, and health | Initializes and uses SQLite; delegates answer generation |
| Dialogue resolver (`src/generation/dialogue_state.py`) | Fresh raw-message domain checks, expiring workflow-state validation, allowlisted fact extraction, contextual-query construction, and deterministic next-state proposals | Reads server-owned state; treats all current and prior user text as untrusted data |
| Answer service (`src/generation/`) | Contextual retrieval orchestration, context construction, three-outcome guardrails, prompt construction, LLM invocation, and citation validation | Uses retrieval backends and the configured OpenAI-compatible LLM endpoint |
| Retrieval (`src/retrieval/`) | Vector, lexical, or hybrid candidate retrieval plus deterministic post-ranking | Reads `chunks.jsonl`; vector and hybrid modes also require embeddings and Qdrant |
| Ingestion (`src/ingestion/`) | Manifest validation, PDF extraction, cleaning, section detection, chunking, metadata enrichment, and reports | Reads `data/raw/`; writes `data/processed/` |
| Vector indexing (`src/vectorstore/`, `src/embeddings/`) | Embeds chunks and upserts their payloads and vectors | Requires the external embeddings API and a reachable Qdrant collection |
| Application storage (`src/storage/`) | Conversations, revisioned dialogue state, messages, ask runs, feedback, and request records | Local SQLite selected by `API_DATABASE_PATH`; completed conversation turns and state transitions are atomic |
| Evaluation (`src/evaluation/`) | Development and holdout retrieval/answer evaluation with provenance and quality gates | Retrieval evaluation can run without the LLM; answer evaluation calls a running API |

## Offline knowledge pipeline

The curated source boundary consists of `data/raw/manifest.json` and its referenced PDFs. The current recorded corpus snapshot contains:

- 14 documents: 10 public documents and 4 clearly labeled synthetic-internal documents;
- 333 PDF pages;
- 279 processed chunks;
- no failed documents and no chunks missing required metadata in the recorded ingestion report.

The preparation stages are:

1. Validate manifest structure, unique document IDs, referenced files, `.pdf` suffixes, and PDF headers.
2. Extract page text with PyMuPDF and preserve one-based page numbers.
3. Normalize text, repair line-break hyphenation, remove repeated header/footer candidates, and detect sections.
4. Create overlapping chunks with document identity, page range, source, topic, confidentiality, authority, content hash, and other metadata.
5. Deterministically enrich subtopics, chunk types, and retrieval priorities while preserving identity fields.
6. Persist `data/processed/chunks.jsonl` and preparation reports.
7. Optionally call the embeddings provider and index the chunk vectors and payloads in Qdrant.

The checked-in indexing report records a prior successful 279-chunk indexing run. A later live validation independently confirmed that the current Qdrant collection is green with 279 stored 1,536-dimensional cosine vectors and valid citation metadata. This confirms the current collection shape and runtime health, not vector or hybrid benchmark quality; the current split-level evaluations remain missing.

See [Knowledge Preparation](KNOWLEDGE_PREPARATION.md) for the data contract, chunking semantics, commands, and reproducibility limits.

## Online request flow

### 1. API, bounded history, and server-owned dialogue state

The client sends a validated request to `POST /ask` or `POST /ask/stream`. An
unknown conversation ID is rejected with HTTP 400 rather than silently creating
state. When conversation support is enabled, the API loads recent user/assistant
messages and an optional revisioned `DialogueState` from SQLite before retrieval.
The state is not accepted from request JSON.

The resolver then performs this deterministic sequence:

1. Inspect the raw current message independently for a supported-domain switch,
   unsupported-domain switch, attempted control-state assignment, or unsafe
   override request.
2. Validate that any stored state is still expecting a reply, has continuation
   turns remaining, and has not passed its timestamp expiry.
3. Extract only fields allowlisted for the active security-incident,
   software-request, or access-request workflow.
4. Build a concise contextual retrieval query from a fixed workflow template and
   JSON-quoted user-reported values.
5. Keep the original current message unchanged for persistence and raw-domain
   guardrails.

Alert text, filenames, file interaction, timestamps, device identifiers,
credential/MFA confirmations, software names, systems, access levels, and business
justifications are conversational facts reported by the user. They are not policy,
approval, or authorization. A filename that resembles an instruction remains a
literal filename, and text such as `active_task=...` cannot modify server state.

Conversation memory and dialogue state are **not evidence**:

- only user and assistant messages enter bounded prompt history;
- prior numeric citation markers are stripped before reuse;
- conversation/state data never creates source cards or valid citation IDs;
- every policy or procedure claim must still be supported by newly retrieved
  document context.

### 2. Retrieval modes

The request chooses one of three modes:

- **Lexical:** a BM25-style in-process index reads `data/processed/chunks.jsonl`. The index is cached by resolved path and file signature; a thread-safe rebuild occurs after file changes.
- **Vector:** the query is embedded through the configured embeddings provider and searched in Qdrant with optional metadata filters.
- **Hybrid:** vector and lexical candidate lists are combined with reciprocal rank fusion (RRF), then post-ranked.

The score fields are not interchangeable:

- `vector_score` is vector similarity from Qdrant;
- the lexical result `score` is normalized within the current query result list and is a ranking value, not a probability;
- the hybrid result `score` is normalized RRF and is also a ranking value, not calibrated confidence;
- `adjusted_score` is the deterministic post-ranking value used after intent and metadata adjustments.

Vector thresholds are applied only when an actual vector signal exists. A normalized lexical or RRF score is not mislabeled or interpreted as cosine similarity.

### 3. Context and three-outcome answerability

Intent classification, retrieval, post-ranking, and context selection use the safe
contextual query when a follow-up is valid. The context builder removes empty,
duplicate, overlapping, and low-value candidates, prefers relevant authoritative
internal procedure material where the classified intent supports it, and enforces
chunk and character budgets. Each selected document chunk receives a request-local
citation ID.

Answerability receives both the raw current message and contextual query, the active
task, fresh domain diagnostics, retrieved candidates, and selected evidence. An
inherited task therefore cannot hide a domain switch or bypass score, authority, or
topic checks. The pre-generation decision has three outcomes:

- **Grounded answer:** sufficient approved evidence exists; generation may run.
- **Clarification required:** the supported workflow probably continues but the
  expected facts are incomplete; a concise task-specific question is returned
  deterministically without an LLM or citations.
- **Unsupported refusal:** the raw message switches domain, attempts an unsafe
  override, lacks documentary support, or otherwise fails guardrails; no LLM is
  called and citations are empty.

Answerability diagnostics explain the raw/contextual decision, detected topics,
evidence overlap, source authority, active task, and outcome. They remain heuristic
operational diagnostics, not semantic certainty.

### 4. Generation and citations

For supported requests, the answer service sends static system rules, optional
non-citable conversation history, a server-controlled workflow section, explicitly
delimited user-reported facts, and current retrieved document context to the
configured OpenAI-compatible LLM. Incident details must be labelled as reported by
the user. The model may draft the next step but cannot submit a report, create a
software request, grant access, or claim approval.

Post-generation validation checks marker validity and requires citations when configured. Only citations actually used in the final accepted answer are returned. An empty answer, an insufficient-context response, or failed citation validation becomes the standard refusal with no citations.

For active dialogue streaming, model output is buffered until citation and
post-generation validation so instruction-like evidence is not exposed as an
unvalidated delta. `answer_final` and `done` carry the authoritative final answer and
citations. If streaming fails, the API emits an empty `sources` reset and safe
`error`; cancellation emits no final event. Neither case advances or clears dialogue
state or persists partial conversation messages.

### 5. Persistence and source access

SQLite stores ask-run status and selected operational metadata, conversations,
revisioned dialogue state, feedback, and explicit support requests. State uses a
conversation-keyed JSON record with timestamp and compare-and-swap revision. After a
complete answer/refusal/clarification exists, the repository atomically writes exactly
one ask run, the original user message, the final assistant message, and the proposed
state upsert/delete/preserve transition. A revision conflict rolls back the entire
turn. Failed or cancelled streams never reach this finalization boundary. Debug-heavy
retrieval content is omitted from persistence unless `API_STORE_DEBUG` is enabled.

Source cards use backend endpoints rather than filesystem URLs:

- `GET /sources/{doc_id}/metadata`
- `GET /sources/{doc_id}/pdf`
- `HEAD /sources/{doc_id}/pdf`

The source router accepts only manifest-known document IDs, validates their shape, resolves PDFs beneath `data/raw`, and serves them inline.

## Failure behavior

The system favors explicit failure or refusal over an ungrounded answer:

| Condition | Behavior |
| --- | --- |
| Invalid request or unknown conversation ID | FastAPI validation error or HTTP 400 |
| Unsupported domain, no retrieval results, unusable context, or insufficient retrieval evidence | Standard no-information refusal; LLM is not called; citations are empty |
| Supported continuation with insufficient requested detail | Deterministic task-specific clarification; LLM is not called; citations are empty |
| Fresh domain switch during an active workflow | No intent inheritance; raw question is evaluated independently; state is cleared only with final atomic persistence |
| Attempted state assignment or fake authority in user text | Input remains untrusted; control state/permissions do not change; deterministic checks still apply |
| Missing LLM configuration or provider failure | HTTP 500 on `/ask`; safe `error` event on `/ask/stream`; an error ask run is recorded |
| Invalid or missing required citations in generated text | Post-generation refusal with empty citations |
| Qdrant readiness failure | `/health` reports a degraded dependency; vector and hybrid requests fail rather than silently changing retrieval semantics |
| Lexical chunk file changes during cache construction | The index build retries once and then fails explicitly instead of publishing an unstable index |
| LLM stream fails after text has been emitted | The provider does not retry the stream and risk duplicating text; the API returns a safe terminal error |
| Active dialogue stream fails or is cancelled before `answer_final` | Conversation messages and dialogue state remain unchanged; partial citations are cleared on failure |
| Dialogue-state CAS conflict during finalization | The ask run, both messages, and state transition are rolled back together |
| Unknown or unsafe source path | HTTP 400 or 404; no arbitrary filesystem access |

Lexical retrieval itself does not need Qdrant, although the aggregate health endpoint still reports Qdrant as degraded when its readiness check fails.

## Trust model and security assumptions

The architecture separates three kinds of truth across four trust zones:

- **Policy truth** comes only from selected, approved corpus documents; only these
  sources receive citation IDs.
- **Workflow truth** is server-owned code/state: active task, requested fields,
  expiry, remaining turns, and permitted transitions.
- **Conversational facts** are untrusted values reported by the user. They may appear
  in a labelled draft but never become policy, approval, or a citation source.

The trust zones are:

1. **User/client input is untrusted.** Pydantic schemas bound request shapes and numeric limits; source identifiers are separately validated.
2. **The document corpus is curated input.** Manifest validation establishes file and metadata integrity, but the pipeline does not provide malware scanning, content moderation, or adversarial-document isolation. Unreviewed documents should not be added to `data/raw`.
3. **SQLite and repository artifacts are operator-controlled local state.** They may contain questions, answers, and feedback and should be protected as application data.
4. **Embedding, LLM, and Qdrant endpoints are separate service boundaries.** Requests may contain user questions or document text. Operators must select endpoints and retention policies appropriate for their data classification.

CORS configuration is a browser interoperability control, not authentication. The demo does not implement user authentication, tenant isolation, per-document access-control lists, encryption key management, rate limiting, or audit-grade tamper protection. Internal confidentiality metadata influences retrieval filtering and ranking but is not an authorization boundary.

## Dependencies

The main runtime dependencies are:

- PyMuPDF for text extraction;
- FastAPI and Uvicorn for the API;
- Streamlit for the browser client;
- SQLite for local application records;
- the OpenAI SDK and configured endpoints for embeddings and LLM generation;
- Qdrant for vector storage and search.

Lexical retrieval provides a local retrieval path, but a supported answer still requires a configured LLM unless pre-generation guardrails refuse the question.

## Non-goals and known limitations

- The four synthetic-internal documents are demo content, not actual Comtrade policy and not authoritative operational instructions.
- The corpus is a curated snapshot; there is no scheduler, connector, change approval workflow, automatic freshness check, deletion propagation, or incremental indexing protocol.
- PDF extraction is text-based. OCR, scanned-document recovery, table reconstruction, and rich layout preservation are not implemented.
- Answerability is deterministic and explainable but heuristic; it is not a trained semantic classifier.
- Retrieval evaluation measures ranking and source coverage, not factual correctness. Answer evaluation uses deterministic rubric proxies and refusal/citation checks, not human adjudication.
- SQLite is appropriate for the demo, not a horizontally scaled multi-worker deployment without additional design work.
- Dialogue state supports only allowlisted security-incident, software-request, and access-request continuations for at most two expected turns; it is not unrestricted long-term memory or an autonomous agent.
- State transitions use optimistic compare-and-swap within one process/database, not distributed workflow coordination.
- API handlers currently invoke synchronous retrieval, storage, and provider operations from async routes. This is acceptable for the demo workload but can block the event loop under concurrency.
- There is no automatic fallback from vector or hybrid mode to lexical mode when external dependencies fail. Retrieval mode changes must be explicit and observable.
- There is no guarantee that an external OpenAI-compatible provider implements identical streaming, token, retry, or data-retention behavior.
- Qdrant infrastructure and limited vector/hybrid runtime paths were live-validated, but current vector/hybrid split benchmarks and external-LLM answer evaluation were not completed and must not be inferred from health checks.

## Operational observability

The API exposes `/health` with application version, SQLite status, Qdrant status, provider labels, collection name, and streaming configuration. Answer results record stage timing, retrieval mode, guardrail outcome, model metadata, and token usage when the provider supplies it. Retrieval debug details are returned only when requested and are persisted only when explicitly enabled.

Generated preparation, indexing, retrieval-evaluation, and answer-evaluation reports are evidence snapshots. Each should be interpreted with its recorded dataset, configuration, revision, dirty-tree state, and dependency availability rather than as timeless performance guarantees.
