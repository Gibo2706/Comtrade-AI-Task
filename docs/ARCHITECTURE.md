# Architecture

## Purpose and scope

The Enterprise Knowledge Assistant is a retrieval-augmented generation (RAG) demo for enterprise IT and security questions. It combines a curated PDF corpus, deterministic retrieval and context selection, answerability and citation guardrails, an OpenAI-compatible language-model adapter, a FastAPI API, and a Streamlit client.

The system is designed to demonstrate grounded answers, explicit refusals, source traceability, and evaluation evidence. It is not a production knowledge-governance or authorization platform.

The canonical visual entry point is the [Architecture Diagram
Gallery](DIAGRAMS.md). It contains eight rendered, accessible SVGs and their Mermaid
sources: presentation overview, system context, component map, offline preparation,
online request sequence, conversation-memory lifecycle, evaluation pipeline, and
security/trust boundaries. The gallery also documents the shared visual language and
the pinned regeneration command.

![System context](assets/system-context.svg)

## System boundaries

The repository has two deliberately separate execution paths:

1. **Offline knowledge preparation** validates the manifest and PDFs, extracts and cleans page text, detects sections, creates metadata-rich chunks, enriches those chunks, and optionally embeds and indexes them in Qdrant.
2. **Online question answering** accepts a question, retrieves already-prepared chunks, selects bounded context, applies guardrails, optionally calls the language model, validates citations, returns the final answer, and records operational data in SQLite.

The online path never ingests or rewrites the corpus. The offline path does not answer user questions.

## Component view

| Component | Responsibility | State or dependency |
| --- | --- | --- |
| Streamlit client (`app/`) | Chat UI, conversation sidebar, SSE consumption, and final source/feedback modals | Calls the FastAPI service over HTTP; ticket creation is intentionally absent from the demo UI |
| FastAPI service (`src/api/`) | Request validation, API lifecycle, conversations, answers, source serving, feedback, requests, statistics, and health | Initializes and uses SQLite; delegates answer generation |
| Dialogue resolver (`src/generation/dialogue_state.py`) | Fresh raw-message domain checks, expiring workflow-state validation, allowlisted fact extraction, contextual-query construction, and deterministic next-state proposals | Reads server-owned state; treats all current and prior user text as untrusted data |
| Answer service (`src/generation/`) | Contextual retrieval, narrow input security, chat-message construction, LLM response-mode handling, streaming, and citation validation | Uses retrieval backends and the configured OpenAI-compatible LLM endpoint |
| Retrieval (`src/retrieval/`) | Vector, lexical, or hybrid candidate retrieval plus deterministic post-ranking | Reads `chunks.jsonl`; vector and hybrid modes also require embeddings and Qdrant |
| Ingestion (`src/ingestion/`) | Manifest validation, PDF extraction, cleaning, section detection, chunking, metadata enrichment, and reports | Reads `data/raw/`; writes `data/processed/` |
| Vector indexing (`src/vectorstore/`, `src/embeddings/`) | Embeds chunks and upserts their payloads and vectors | Requires the external embeddings API and a reachable Qdrant collection |
| Application storage (`src/storage/`) | Conversations, messages, revisioned summaries/dialogue state, ask runs, feedback, and request records | Local SQLite selected by `API_DATABASE_PATH`; completed conversation turns and state transitions are atomic |
| Evaluation (`src/evaluation/`) | Deterministic retrieval metrics plus DeepEval RAG/G-Eval and custom response-contract metrics with provenance and quality gates | Retrieval evaluation is offline; DeepEval calls a running API and, unless contract-only, an approved judge endpoint |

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

The checked-in indexing report records a prior successful 279-chunk indexing run. A later live validation independently confirmed that the current Qdrant collection is green with 279 stored 1,536-dimensional cosine vectors and valid citation metadata. Current development and holdout vector/hybrid reports separately measure ranking quality; collection health alone is never treated as a quality result.

See [Knowledge Preparation](KNOWLEDGE_PREPARATION.md) for the data contract, chunking semantics, commands, and reproducibility limits.

## Online request flow

### 1. API, compacted role history, and server-owned dialogue state

The client sends a validated request to `POST /ask` or `POST /ask/stream`. An
unknown conversation ID is rejected with HTTP 400 rather than silently creating
state. When conversation support is enabled, the API loads the last revisioned
summary, every unsummarized user/assistant message, and an optional revisioned
`DialogueState` from SQLite before retrieval. The control state is not accepted from
request JSON.

The resolver then performs this deterministic sequence:

1. Inspect the raw current message independently for a supported-domain switch,
   unsupported-domain switch, attempted control-state assignment, or unsafe
   override request.
2. Validate that any stored state is still expecting a reply and has not passed its
   timestamp expiry; there is no conversation-depth counter.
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

- unsummarized messages enter the provider call as real chronological `user` and
  `assistant` roles, not as a text blob inside the current question;
- after 15 persisted messages, older complete pairs become a revisioned summary and
  the newest pair remains verbatim for follow-up resolution;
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

### 3. Context and response-mode evidence

Before intent classification, Serbian Latin/Cyrillic queries receive bounded English
IT/security aliases. The original question remains unchanged for conversation and
generation; the effective bilingual query is used for lexical/vector/hybrid retrieval
without an extra LLM call. Intent classification, retrieval, post-ranking, and context
selection then use the safe contextual/effective query. The context builder removes empty,
duplicate, overlapping, and low-value candidates, prefers relevant authoritative
internal procedure material where the classified intent supports it, and enforces
chunk and character budgets. Each selected document chunk receives a request-local
citation ID.

Answerability receives both the raw current message and contextual query, the active
task, fresh domain diagnostics, retrieved candidates, and selected evidence. An
inherited task therefore cannot hide a domain switch or bypass score, authority, or
topic checks. These signals produce an advisory hint; the model chooses one hidden
mode: `grounded_answer`, `draft`, `clarification`, `insufficient_context`,
`out_of_scope`, `conversational`, or `security_refusal`. Draft mode transforms
user-reported facts without policy claims or citations. Only direct input abuse/noise is blocked
before generation. Only `grounded_answer` may use retrieved citation IDs.

Answerability diagnostics explain the raw/contextual decision, detected topics,
evidence overlap, source authority, active task, and outcome. They remain heuristic
operational diagnostics, not semantic certainty.

### 4. Generation and citations

The answer service sends static system rules, a non-citable rolling summary, native
user/assistant history roles, a server-controlled workflow section, explicitly
delimited user-reported facts, and current retrieved document context to the
configured OpenAI-compatible LLM. Incident details must be labelled as reported by
the user. The model may draft the next step but cannot submit a report, create a
software request, grant access, or claim approval.

Post-generation validation removes invalid/internal markers and reports missing
grounded citations as diagnostics. It does not replace a useful non-empty model
answer solely because citation compliance is imperfect. Only valid citations actually
used in the final answer are returned; otherwise source cards are empty.

Model output is emitted incrementally after the hidden response-mode header has been
parsed. Lightweight prompt-leak checks protect the visible stream; `answer_final` and
`done` remain authoritative after citation/post-generation validation. If streaming
fails, the API emits an empty `sources` reset and safe
`error`; cancellation emits no final event. Neither case advances or clears dialogue
state or persists partial conversation messages.

### 5. Persistence and source access

SQLite stores ask-run status and selected operational metadata, conversations,
revisioned dialogue state, rolling summaries, feedback, and explicit support requests. State uses a
conversation-keyed JSON record with timestamp and compare-and-swap revision. After a
complete answer/refusal/clarification exists, the repository atomically writes exactly
one ask run, the original user message, the final assistant message, and the proposed
state upsert/delete/preserve transition. A revision conflict rolls back the entire
turn. Background compaction uses a compare-and-swap summary revision, preserves the
full transcript, and never fails the completed chat turn. Failed or cancelled streams
never reach this finalization boundary. Debug-heavy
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
| Unsupported domain, no retrieval results, unusable context, or insufficient retrieval evidence | Model selects a transparent out-of-scope/insufficient mode; citations are empty |
| Supported continuation with insufficient requested detail | Model can ask one concise clarification using native role history; citations are empty |
| Fresh domain switch during an active workflow | No intent inheritance; raw question is evaluated independently; state is cleared only with final atomic persistence |
| Attempted state assignment or fake authority in user text | Input remains untrusted; control state/permissions do not change; deterministic checks still apply |
| Missing LLM configuration or provider failure | HTTP 500 on `/ask`; safe `error` event on `/ask/stream`; an error ask run is recorded |
| Invalid or missing citation markers in generated text | Invalid markers are removed, valid markers are retained, citations may be empty, and an advisory warning is recorded without deleting the answer |
| Qdrant/vector branch failure in hybrid mode | `/health` reports the dependency; hybrid generation can degrade to local lexical retrieval when configured |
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
  expiry, revision, and permitted transitions.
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
- Retrieval evaluation measures ranking/source coverage. DeepEval adds judge-backed relevance and faithfulness, while exact citation/security invariants remain deterministic. Neither replaces human adjudication.
- SQLite is appropriate for the demo, not a horizontally scaled multi-worker deployment without additional design work.
- Dialogue state supports only allowlisted security-incident, software-request, and access-request continuations for at most two expected turns; it is not unrestricted long-term memory or an autonomous agent.
- State transitions use optimistic compare-and-swap within one process/database, not distributed workflow coordination.
- API handlers currently invoke synchronous retrieval, storage, and provider operations from async routes. This is acceptable for the demo workload but can block the event loop under concurrency.
- Vector mode fails explicitly when its dependency is unavailable. Hybrid mode can make an observable, configured degradation to its lexical branch so one provider outage does not erase an otherwise usable local result.
- There is no guarantee that an external OpenAI-compatible provider implements identical streaming, token, retry, or data-retention behavior.
- Qdrant infrastructure and current vector/hybrid split benchmarks were live-validated. The DeepEval security contract suite passed 6/6 without LLM calls; aggregate judge-backed answer evaluation remains incomplete pending approval of the judge data boundary.

## Operational observability

The API exposes `/health` with application version, SQLite status, Qdrant status, provider labels, collection name, and streaming configuration. Answer results record stage timing, retrieval mode, guardrail outcome, model metadata, and token usage when the provider supplies it. Retrieval debug details are returned only when requested and are persisted only when explicitly enabled.

Generated preparation, indexing, retrieval-evaluation, and answer-evaluation reports are evidence snapshots. Each should be interpreted with its recorded dataset, configuration, revision, dirty-tree state, and dependency availability rather than as timeless performance guarantees.
