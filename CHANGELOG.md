# Changelog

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

Current measured split-level retrieval evidence remains lexical-only. Development lexical Hit@3 is `0.9000` and passes the `0.85` gate; holdout lexical Hit@3 is `0.7692` and **fails** that gate. A subsequent live pass confirmed a green Qdrant collection with 279 stored 1,536-dimensional cosine vectors, a healthy isolated API, deterministic no-LLM refusals in lexical/vector/hybrid modes, the refusal SSE contract, and inline source PDF `HEAD`/`GET`. A real Chrome startup/configuration smoke also passed with the configured API URL, healthy dependency indicators, usable lexical/new-conversation controls, and no severe console or functional HTTP errors. Full vector/hybrid split evaluations, supported external-LLM generation, aggregate answer evaluation, and the remaining browser interaction matrix were not completed. No result is inferred or fabricated for those checks.
