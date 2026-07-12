# Changelog

## Unreleased — 2026-07-13

- Rebuilt the complete architecture visual package as eight canonical Mermaid/SVG
  pairs: overview, system context, component map, offline knowledge preparation,
  online RAG sequence, conversation-memory lifecycle, evaluation pipeline, and
  security/trust boundaries. Added one shared accessible theme, a pinned Mermaid CLI
  renderer, a diagram gallery, presentation order, and source/render integrity tests.
  The complete offline release gate now passes **392 tests**.

- Integrated and pinned DeepEval `4.1.0` as the primary semantic answer-quality
  framework.
  Supported RAG cases use Answer Relevancy, Faithfulness, and Contextual Relevancy;
  unsupported/security cases use G-Eval Scope Response Quality.
- Added an OpenAI-compatible DeepEval judge adapter using optional
  `DEEPEVAL_JUDGE_*` overrides with application `LLM_*` fallback. Repository runs
  disable DeepEval cloud upload, tracing, telemetry, and automatic dotenv loading.
- Added a custom deterministic DeepEval Response Contract metric that separates
  grounded answers, LLM-owned out-of-scope responses, and no-LLM security refusals.
  Removed the obsolete assumption that every unsupported question must bypass the LLM.
- Added privacy-safe `--deepeval-contract-only` execution and a six-case English,
  Serbian Latin, and Serbian Cyrillic security dataset. The live contract report passed
  6/6 with no application/judge LLM calls, average 1 ms and p95 1 ms in the retained
  report artifact.
- Disabled DeepEval's optional pytest/rerun plugins in the deterministic unit-test
  suite after the rerun plugin attempted to open a socket during pytest startup.
- Added real DeepEval 4.1 metric-lifecycle integration tests and completed the final
  offline release gate with **391 passing tests**.

- Reworked the assistant from a deterministic FAQ/refusal flow into a chat-first RAG
  flow with hidden LLM response modes for grounded answers, clarification,
  insufficient context, out-of-scope requests, normal conversation, and security
  refusal. Added a dedicated uncited draft mode for transforming user-reported
  conversation facts; only grounded mode can retain citations.
- Fixed the observed lost-laptop regression where streamed draft text was replaced
  at finalization by `required_citations_missing`, and removed internal `[int_...]`
  source-ID markers from user-visible answers.
- Converted post-generation citation/mode mismatches from destructive refusals into
  advisory diagnostics: invalid markers are sanitized, missing citations leave empty
  source cards, and the LLM's non-empty answer remains authoritative. Prompt leakage
  and direct input-security violations remain hard blocks.
- Narrowed the deterministic input guard to noise/abuse, prompt extraction, rule
  bypass, and state-assignment attempts; meaningful short chat reaches the LLM.
  Added Serbian Latin/Cyrillic prompt-extraction and bypass detection while preserving
  legitimate defensive-security questions.
- Send persisted history as native chronological `user`/`assistant` messages instead
  of embedding a labelled transcript inside the current user prompt.
- Added revisioned conversation summaries after 15 persisted messages, kept the
  newest completed pair verbatim, removed the six-turn prompt cap, and removed the
  workflow depth counter.
- Added persisted, titled conversation navigation in Streamlit with reopen, switch,
  new-chat, and delete behavior plus one non-persisted welcome message.
- Added animated three-dot waiting feedback and restored visible model-delta
  streaming for active workflows; final text/citations remain authoritative.
- Added compact Sources and Feedback actions below each answer; both open modal
  dialogs instead of consuming transcript space.
- Removed IT ticket/request creation from the Streamlit UI to keep the assignment
  focused on retrieval, grounding, evaluation, memory, citations, and feedback.
- Added Serbian Latin/Cyrillic query detection and bounded English IT/security aliases
  before intent detection and lexical/vector/hybrid retrieval, without an extra LLM
  call. Added real 11-question Serbian lexical, vector, and hybrid development reports
  with Hit@1/Hit@3/Hit@5/MRR `1.0000` and explicit non-holdout limitations.
- Added best-effort incident-draft follow-through so known facts are reused and an
  ambiguous ticket-versus-supervisor destination no longer causes a clarification
  loop.
- Bounded provider latency with an 8.5-second request deadline, one application
  attempt, disabled SDK retries, smaller output budget, bounded embedding/Qdrant
  waits, and lexical degradation for a failed hybrid vector branch.
- Generated current schema-v2 development and holdout vector/hybrid reports against
  the live 279-vector Qdrant collection. Vector passes both Hit@3 gates; hybrid passes
  development and narrowly fails holdout (`0.8462 < 0.85`).
- Passed the repository's 12/12 bound-API smoke with the configured external model,
  including supported generation, out-of-scope handling, true SSE streaming,
  feedback, statistics, and PDF source serving. A separate Serbian Figma conversation
  confirmed cited follow-up memory and sub-eight-second completion.
- Updated architecture, memory, security/defense, demo, evaluation, checklist,
  diagrams, and SoT documentation. The isolated suite now passes with **391 tests**.

## 1.0.0 — 2026-07-11

- Corrected retrieval evaluation to use supported-only Hit@K and MRR denominators.
- Added validated development and frozen/seen holdout datasets with provenance-rich schema-v2 reports.
- Added answer-contract metrics for refusal, LLM bypass, citation leakage, source use, required terms, and failure reasons.
- Clarified vector, lexical, RRF, and adjusted score semantics throughout diagnostics and reports.
- Added a thread-safe, freshness-aware lexical index cache.
- Hardened selected-evidence answerability and score guardrails while preserving deterministic refusal.
- Made final validated citations authoritative in streaming and prevented retry after partial model output.
- Tightened bounded conversation-memory behavior and deterministic persistence ordering.
- Added typed, revision-checked, expiring server-owned dialogue state for narrow security-incident, software-request, and access-request continuations.
- Added fresh raw-message domain checks, allowlisted user-reported field extraction, injection-resistant contextual retrieval queries, and explicit grounded/clarification/refusal outcomes.
- Made clarification deterministic with no LLM call or citations, and kept unsupported, score, and citation guardrails authoritative over inherited tasks.
- Made conversational turn finalization atomic across ask runs, original/final messages, citations, and state transitions; failed or cancelled streams do not complete a task, and active-dialogue model output is buffered until validation.
- Added an automated in-process FastAPI regression for the exact two-turn malware/`scan-and-remove.exe` flow plus lost-device, MFA, software/access, domain-switch, injection, state-tampering, citation-boundary, and stream-failure cases.
- Centralized API release version `1.0.0`, removed import-time database initialization, and added offline CI.
- Made the Streamlit backend URL configurable through `API_BASE_URL`; a real Chrome startup scenario now initializes the configured URL without manual editing.
- Added architecture, preparation, evaluation, demo, defense, and submission documentation.

At the final offline checkpoint, the complete isolated suite passed with **249 tests**, compileall passed for `src`, `app`, and `tests`, and the offline verifier repeated the same 249-test result plus the development lexical gate. Documentation/link, strict-JSON, whitespace, and SVG checks passed. The runtime SQLite file remained unchanged within the validation session and was removed from Git tracking. The exact two-turn malware evidence is an automated service-level test with temporary SQLite and controlled dependencies; it is not a live external-model browser result.

At the `1.0.0` snapshot, measured split-level retrieval evidence was lexical-only.
Development lexical Hit@3 was `0.9000`; holdout lexical Hit@3 was `0.7692` and
failed the gate. Later Unreleased evidence above supersedes only the runtime and
vector/hybrid gaps; aggregate answer evaluation and the final browser interaction
matrix remain incomplete.
