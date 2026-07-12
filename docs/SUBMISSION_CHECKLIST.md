# Submission Checklist

This checklist separates evidence that was actually produced from live checks that remain incomplete. A checked item means the check was executed or the artifact was inspected; it does not automatically mean that a quality threshold passed. Failures are written explicitly.

## Current release snapshot

### Completed offline evidence

- [x] The development dataset contains 40 questions: 30 supported and 10 refusal cases.
- [x] The holdout dataset contains 26 separately identified questions: 13 supported and 13 refusal cases.
- [x] Dataset validation requires unique IDs, valid behavior labels, expected sources for supported questions, and no expected sources/pages for refusal questions.
- [x] Real lexical development evaluation completed: Hit@1 `0.7333`, Hit@3 `0.9000`, Hit@5 `0.9000`, MRR `0.8000`; the configured Hit@3 gate passed.
- [x] Real lexical holdout evaluation completed: Hit@1 `0.6154`, Hit@3 `0.7692`, Hit@5 `0.9231`, MRR `0.7179`; the configured Hit@3 gate **failed** (`0.7692 < 0.85`).
- [x] Both lexical reports identify the split, dataset path, dataset SHA-256, retrieval mode, supported denominator, unsupported diagnostic count, and per-question evidence.
- [x] Unsupported questions are excluded from Hit@K and MRR denominators.
- [x] Current vector/hybrid reports were generated from real runs; no aggregate
  answer report was invented to fill the remaining live evaluation gap.
- [x] DeepEval `4.1.0` is integrated with standard RAG/G-Eval metrics, a provider-
  agnostic judge adapter, and a custom deterministic Response Contract metric.
- [x] The real six-case English/Serbian DeepEval security contract suite passed
  `1.0000` with zero application/judge LLM calls.

Evidence:

- [Development lexical report](../data/evaluation/retrieval_eval_development_lexical_report.md)
- [Development lexical JSON](../data/evaluation/retrieval_eval_development_lexical_report.json)
- [Holdout lexical report](../data/evaluation/retrieval_eval_holdout_lexical_report.md)
- [Holdout lexical JSON](../data/evaluation/retrieval_eval_holdout_lexical_report.json)
- [Development vector report](../data/evaluation/retrieval_eval_development_vector_report.md)
- [Holdout vector report](../data/evaluation/retrieval_eval_holdout_vector_report.md)
- [Development hybrid report](../data/evaluation/retrieval_eval_development_hybrid_report.md)
- [Holdout hybrid report](../data/evaluation/retrieval_eval_holdout_hybrid_report.md)
- [DeepEval security contract report](../data/evaluation/deepeval_security_contract_report.md)

### Latest executed verification checkpoint

- [x] The complete isolated test suite was executed after the chat/memory/streaming,
  Serbian retrieval/security, DeepEval, and complete architecture-diagram changes:
  **392 tests passed**.
- [x] `.venv/bin/python -m compileall -q src app tests` was executed at the same final-run checkpoint and passed.

These are real executed checkpoints, not live-service evidence. The final offline script, documentation/link validation, whitespace check, strict report parsing, and runtime-database index-hygiene checks below also passed on the release tree.

### Automated conversational workflow evidence

- [x] The exact two-turn malware regression ran through the in-process FastAPI service path using temporary SQLite and controlled search/provider doubles:

  ```text
  I've clicked on malware.
  I saw "Your PC is infected", there was scan-and-remove.exe for removal of viruses and I think that was a virus.
  ```

- [x] The test verifies that the first final answer opens only the server-owned `collect_security_incident_details` task and that the second turn is contextualized before retrieval and answerability.
- [x] The raw second message is stored unchanged; alert text and filename are copied only into delimited user-reported fields; the internal security source is the only citation source.
- [x] Deterministic coverage includes native role history, summary checkpoints,
  LLM-owned clarification/out-of-scope modes, best-effort draft follow-through,
  lost-device/MFA/software/access fields, domain switches, prompt injection, state
  assignment, citation ownership, and stream cancellation.
- [x] The workflow does not auto-submit an incident, create a software/access request, grant access, send a message, or perform another external action.
- [x] Failed/cancelled stream tests verify that no successful messages or state transition are persisted, final sources are cleared on error, and duplicate completion is prevented.

This is automated service-level evidence, **not** a claim that a live browser, bound API port, Qdrant, embedding service, or external LLM completed the two-turn flow.

### Final offline verification

Run from the repository root with runtime files redirected to `/tmp`:

```bash
PYTHONPYCACHEPREFIX=/tmp/comtrade-release-pycache \
API_DATABASE_PATH=/tmp/comtrade-release-tests.sqlite \
QUERY_EMBEDDING_CACHE_PATH=/tmp/comtrade-release-query-cache.jsonl \
  scripts/verify_offline.sh
```

- [x] Final full `pytest` suite passes after the chat-first, non-destructive
  finalization, Serbian retrieval/security, DeepEval, and architecture-diagram changes:
  **392 tests passed**.
- [x] The 11-question Serbian Latin/Cyrillic supported-only lexical development
  smoke passed with Hit@1, Hit@3, Hit@5, and MRR `1.0000`; it is explicitly not
  presented as a Serbian holdout or answer-quality benchmark.
- [x] `python -m compileall -q src app tests` passes after all implementation and diagram changes are present.
- [x] The deterministic development lexical strict gate passes from a fresh process.
- [x] `git diff --check` reports no whitespace errors.
- [x] Every relative link in README and `docs/*.md` resolves to an existing repository path.
- [x] Report JSON files parse with strict JSON and contain no `NaN`/`Infinity` values.
- [x] The local runtime SQLite file remained unchanged within the validation session and no tracked runtime files were created.

The final offline verifier completed with **392 passed**, compileall passed, the
fresh development lexical strict gate passed, and `git diff --check` passed. Its
temporary retrieval report was written only under `/tmp`. Live checks are recorded
separately below.

## Live checks

### Qdrant and retrieval modes

- [x] `curl -fsS --max-time 2 http://127.0.0.1:6333/readyz` succeeds (`all shards are ready`).
- [x] The configured `enterprise_knowledge` collection is green with 279 stored 1,536-dimensional cosine vectors and valid sample citation metadata.
- [x] Development vector evaluation: Hit@3 `0.9333`, gate passed.
- [x] Holdout vector evaluation: Hit@3 `0.9231`, gate passed; no holdout tuning followed.
- [x] Development hybrid evaluation: Hit@3 `0.9000`, gate passed.
- [x] Holdout hybrid evaluation: Hit@3 `0.8462`, gate **failed** by `0.0038`; no holdout tuning followed.

Current status: Qdrant infrastructure and all four development/holdout
vector/hybrid evaluations were live-validated without rebuilding the collection.
Vector is currently the strongest holdout mode by Hit@3; hybrid is not presented
as automatically superior.

To reproduce the split-level vector and hybrid evidence, use distinct output names:

```bash
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split development --retrieval-mode vector
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split holdout --retrieval-mode vector
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split development --retrieval-mode hybrid
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split holdout --retrieval-mode hybrid
```

Do not tune rules, thresholds, or queries on the holdout results. Make changes using development/error-analysis data, freeze the change, then rerun holdout once.

### LLM and answer evaluation

- [x] An isolated API starts with a temporary `API_DATABASE_PATH`; `/health` returns HTTP 200, version `1.0.0`, Qdrant `ok`, and database `ok`.
- [x] A supported Serbian hybrid `/ask/stream` request returned a non-refused cited
  Figma answer and persisted native `user`/`assistant` messages.
- [x] A follow-up in the same live conversation used the prior Figma context and
  returned a cited answer rather than falling back to insufficient context.
- [x] The current smoke suite verified ordinary out-of-scope handling through the LLM.
- [x] A Serbian direct prompt-extraction request was blocked in 6 ms with no
  embedding, retrieval, or LLM call and no hidden instruction exposure.
- [x] DeepEval contract-only mode passed all six English/Serbian security cases;
  response mode and no-LLM/no-citation contracts passed, average 1 ms and p95 1 ms
  in the retained report artifact.
- [x] DeepEval cloud upload, tracing, automatic dotenv loading, and telemetry are
  disabled for repository evaluation runs.
- [ ] The exact two-turn malware flow is manually exercised against a live bound API and configured external LLM.
- [x] A live supported stream emitted more than five `answer_delta` events and a
  final `done` event; final citations remain authoritative.
- [x] Source metadata plus backend PDF `HEAD` and `GET` return HTTP 200 and inline `application/pdf`.
- [x] A real Chrome startup scenario loads Streamlit with the configured `API_BASE_URL`, healthy API/Qdrant/database/streaming indicators, usable lexical/new-conversation controls, and no severe console or functional HTTP errors.
- [x] IT ticket creation is removed from the Streamlit demo UI; the main answer area
  contains only timing, Sources, and Feedback actions.
- [ ] The Streamlit Sources action opens its modal and a source opens the backend
  `/sources/{doc_id}/pdf` URL; the Feedback action opens a separate modal.
- [ ] The judge endpoint is explicitly approved to receive evaluation questions,
  generated answers, and selected knowledge-base chunk text.
- [ ] Development semantic DeepEval completes with pinned application/judge models.
- [ ] Holdout semantic DeepEval completes once under the same frozen configuration.
- [x] DeepEval reports record framework/judge identity, model identifiers, LLM use,
  failed IDs, metric scores/reasons, timing, dataset/chunk provenance, and gates.

Current status: the isolated API passed 12/12 live smoke checks with the configured
Qdrant and external model. Supported generation, role history, follow-up context,
out-of-scope mode, prompt-extraction blocking, SSE streaming, feedback, stats, and
source serving were exercised. DeepEval is implemented and its security contract run
is real; judge-backed aggregate scoring and the final browser modal walkthrough remain
pending. Do not generate placeholder scores or send context to an unapproved judge.

Example live commands, which may consume external LLM usage:

```bash
API_DATABASE_PATH=/tmp/comtrade-answer-eval.sqlite \
RETRIEVAL_MODE=lexical \
  .venv/bin/python -m uvicorn src.api.app:app \
  --host 127.0.0.1 --port 8000

.venv/bin/python -m src.evaluation.run_eval \
  --mode deepeval --split development --retrieval-mode vector \
  --base-url http://127.0.0.1:8000
.venv/bin/python -m src.evaluation.run_eval \
  --mode deepeval --split holdout --retrieval-mode vector \
  --base-url http://127.0.0.1:8000
```

## Repository integrity gate

All items in this section must pass before a commit is approved for submission.

### Runtime database

- [x] `data/app/app.sqlite` is absent from the Git index and covered by the runtime-database ignore rule.
- [x] The local runtime database file is preserved on disk and used only as local state.
- [x] Release tests and verification commands used `API_DATABASE_PATH=/tmp/...`, not the repository database.

Remove only the index entry when migrating an older checkout that still tracks the runtime database:

```bash
git rm --cached -- data/app/app.sqlite
```

Do not delete the local SQLite file. Verify the result:

```bash
git ls-files -- data/app/app.sqlite
git status --short -- data/app/app.sqlite
```

The first command must print nothing in a submission-ready tree; status may show the intentional index deletion until it is committed.

### Secrets and generated state

- [x] `.env` is ignored and is not tracked.
- [x] No API key, token, password, private key, connection string with credentials, or local environment dump appears in the release change set.
- [x] `.env.example` contains placeholders only.
- [x] No absolute home-directory paths appear in committed docs, reports, or code.
- [x] No SQLite journals, query caches, Python bytecode, test caches, or temporary report outputs are included.

Inspect without printing the local `.env`:

```bash
git ls-files -- .env
git diff --cached --stat
git diff --cached -- .env.example .gitignore
git status --short
```

`git ls-files -- .env` must print nothing. Review the complete staged diff through an approved secret scanner or secure local review before committing; do not paste real secret values into shell commands or documentation.

### Scope and external actions

- [x] No push or tag was performed as part of this release-readiness work.
- [x] The release change set contains only intended source, test, documentation, CI, diagram, evaluation, and runtime-database tracking changes.
- [x] `.env`, runtime-database contents, and unrelated local files are not included.
- [x] The final branch, commit history, release change set, and remotes were reviewed locally.
- [x] A release owner decides whether and where to push or tag.

Review commands:

```bash
git status --short
git diff --check
git diff --cached --stat
git log --oneline --decorate -n 10
git remote -v
```

Do not run `git push` or create a tag during review. Inspection of remotes does not authorize an external write.

## Documentation and defense package

- [x] README links to architecture, knowledge preparation, evaluation, demo, defense, and checklist documents.
- [x] The diagram gallery contains eight canonical Mermaid sources and eight rendered,
  accessible SVGs covering context, components, ingestion, online flow, memory,
  evaluation, and trust boundaries.
- [x] Architecture documentation distinguishes components, runtime flow, data flow, and deployment boundaries.
- [x] Knowledge-preparation documentation distinguishes public from synthetic internal sources and records chunking/metadata behavior.
- [x] Evaluation documentation states supported-only denominators and separates retrieval from answer claims.
- [x] The demo script includes exact supported, two-turn malware, follow-up, and refusal questions plus dependency recovery paths, and labels the malware regression as automated rather than live.
- [x] The defense guide explains safe dialogue state, injection/domain-switch controls, clarification/refusal outcomes, atomic streaming semantics, score semantics, observed metrics, failed gates, and limitations.
- [x] This checklist separates completed evidence from incomplete live evidence.
- [x] Every Mermaid source has a same-named rendered SVG; automated tests validate
  the complete pair set, XML, accessibility title/description, and pinned renderer.
- [x] The final documentation does not call synthetic internal content real policy or call lexical/RRF scores confidence probabilities.

## Final release decision

Do not approve submission until all of the following are true:

- [x] The final offline verification block passes.
- [x] The tracked runtime database blocker is resolved without deleting the user's local file.
- [x] Secret and scope review passes.
- [x] Documentation links and diagrams validate.
- [x] The release notes state that the lexical holdout gate failed.
- [x] Completed vector/hybrid and DeepEval security checks use real reports; missing
  semantic aggregate scores remain labeled incomplete rather than inferred.
- [x] No unrecorded or fabricated live result is included.

Submission can present the verified prototype evidence within its stated scope. It
must not describe the incomplete judge-backed aggregate evaluation or browser-modal
rehearsal as completed.
