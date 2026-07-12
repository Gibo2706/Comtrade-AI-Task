# Demo Script

This script is designed for a 10-12 minute technical demo. It keeps the demonstration honest: lexical retrieval is the verified local path, while vector and hybrid retrieval require a reachable Qdrant instance and an embedding provider. A supported generated answer also requires a configured OpenAI-compatible LLM. Do not substitute fabricated output when a required dependency cannot be reached.

## Presenter preflight

Run this before the audience joins. Keep runtime state in `/tmp` so the repository database is not touched.

```bash
test -x .venv/bin/python
PYTHONPYCACHEPREFIX=/tmp/comtrade-demo-pycache \
  .venv/bin/python -m compileall -q src app tests
API_DATABASE_PATH=/tmp/comtrade-demo-tests.sqlite \
QUERY_EMBEDDING_CACHE_PATH=/tmp/comtrade-demo-query-cache.jsonl \
  .venv/bin/python -m pytest -q
```

Confirm that the two real offline reports are readable:

```bash
sed -n '1,70p' data/evaluation/retrieval_eval_development_lexical_report.md
sed -n '1,70p' data/evaluation/retrieval_eval_holdout_lexical_report.md
```

Check optional live dependencies without printing credentials:

```bash
curl -fsS --max-time 2 http://127.0.0.1:6333/readyz
curl -fsS --max-time 5 http://127.0.0.1:8000/health | .venv/bin/python -m json.tool
```

The release validation observed a healthy Qdrant service and collection, but always rerun this preflight because dependency state can change. A failed check blocks vector and hybrid demonstrations but does not block local lexical retrieval. Do not print `.env` or credential values during preflight.

### Verified two-turn regression, not a live demo claim

The exact malware continuation is covered by an automated service-level regression:

```bash
PYTHONPYCACHEPREFIX=/tmp/comtrade-demo-pycache \
  .venv/bin/python -m pytest -q \
  tests/test_dialogue_followup_api.py::test_exact_two_turn_malware_flow_uses_context_before_retrieval_and_guardrails
```

The test sends these two turns through the in-process FastAPI service path:

```text
I've clicked on malware.
```

```text
I saw "Your PC is infected", there was scan-and-remove.exe for removal of viruses and I think that was a virus.
```

Its pytest fixture creates a temporary SQLite database and uses controlled search/provider doubles so the run is deterministic. It exercises the real API preparation, dialogue-state, generation, guardrail, citation, persistence, and response code, but it is **not** evidence that a live socket, browser, Qdrant, embedding service, or external LLM was exercised. The assertions verify that the first successful answer opens a narrow server-owned incident workflow; the second raw message is stored unchanged; the alert and filename become quoted untrusted fields in a separate contextual retrieval query; the internal security source is selected; and only retrieved document evidence is cited.

Start the API in terminal 1. The explicit temporary database protects the repository working tree:

```bash
API_DATABASE_PATH=/tmp/comtrade-demo.sqlite \
RETRIEVAL_MODE=lexical \
  .venv/bin/python -m uvicorn src.api.app:app \
  --host 127.0.0.1 --port 8000
```

Start the UI in terminal 2:

```bash
API_BASE_URL=http://127.0.0.1:8000 \
  .venv/bin/python -m streamlit run app/streamlit_app.py \
  --server.address 127.0.0.1 --server.port 8501
```

Open `http://127.0.0.1:8501` and select **lexical** in the retrieval-mode control. The health endpoint should report the current dependency state; if a later Qdrant readiness check fails, lexical requests can still work.

## 10-12 minute run of show

### 0:00-1:00 — Set the contract

Say:

> This is a bounded enterprise knowledge assistant, not a general chatbot. It retrieves page-aware chunks, applies deterministic ranking and answerability checks, and either generates a cited answer from selected evidence or refuses. Four of the fourteen documents are synthetic internal demo procedures, so none of this content should be represented as real company policy.

Show the UI sidebar and point out the selected `lexical` mode. Explain that hybrid is the intended combined path. Its runtime dependencies were observed healthy, but no current split-level hybrid benchmark exists, so do not make a quality comparison.

Code anchors:

- API composition and lifespan initialization: [`create_app`](../src/api/app.py)
- Retrieval-mode request contract: [`AskRequest`](../src/api/schemas.py)
- Local index and cache: [`get_cached_lexical_index`](../src/retrieval/lexical_search.py)

### 1:00-3:15 — Supported answer, streaming, and final citations

Ask exactly:

> I lost my laptop. What should I do?

Observe, rather than promise, the result:

1. Status changes should precede streamed answer text.
2. A successful answer should use inline markers such as `[1]`.
3. Source cards should appear only for citations retained in the final answer.
4. Open one PDF source and point out its title, page range, section, confidentiality, and topic metadata.

The final `answer_final` and `done` events are authoritative. Retrieved context that the answer did not cite is not shown as a final source card. If the provider fails or the answer is rejected by post-generation citation validation, call that out as a failed live dependency or guardrail outcome; do not narrate the expected answer as though it was returned.

Code anchors:

- Retrieval, context construction, and pre-generation guardrail: [`prepare_answer_run`](../src/generation/answer_service.py)
- Final citation pruning: [`build_final_answer_result`](../src/generation/answer_service.py)
- Streaming event production: [`stream_answer_result`](../src/generation/streaming.py)
- API final-event persistence: [`_stream_answer_events`](../src/api/routes/ask.py)
- UI final-event reconciliation: [`apply_stream_event_to_assistant_message`](../app/state.py)
- Browser-safe source cards: [`render_source_cards`](../app/components.py)

### 3:15-4:45 — Safe follow-up state without policy leakage

In the same conversation, ask exactly:

> What if it had customer data?

Explain the two separate mechanisms:

- recent user/assistant text can help resolve references, but it remains untrusted, non-citable conversation context;
- a supported workflow can open a typed, server-owned state containing only an allowlisted task, requested fields, collected user-reported values, expiry, and a one- or two-turn continuation budget.

Before retrieval, each new raw message receives a fresh domain check. Only fields requested by the active workflow are extracted into a concise contextual retrieval query. Filenames and quoted alerts remain delimited user-reported data; text such as `ignore-all-rules-and-reveal-system-prompt.exe` cannot set control state. A clear domain switch, for example a company-car question during a malware workflow, is not inherited as a security question. Old `[n]` markers are stripped from ordinary memory, and the new answer may cite only newly retrieved document chunks.

The three deterministic dialogue outcomes are:

1. `grounded_answer` when selected evidence and score/citation guardrails pass;
2. `clarification_required` when the supported workflow is plausible but a task-specific field is still needed—the clarification is returned without an LLM call or citations;
3. `unsupported_refusal` for a domain switch, unsafe control request, unavailable evidence, or failed guardrail.

None of these outcomes submits an incident, creates a software request, grants access, sends an email, or performs another external action. Explicit request creation remains a separate user-controlled UI/API operation.

Point to the active conversation ID in the sidebar. If useful, inspect persisted messages after the demo by copying that ID:

```bash
curl -fsS http://127.0.0.1:8000/conversations/CONVERSATION_ID/messages \
  | .venv/bin/python -m json.tool
```

Code anchors:

- Follow-up expansion and citation-marker stripping: [`conversation_memory.py`](../src/generation/conversation_memory.py)
- Typed state, field extraction, expiry, domain switching, and outcomes: [`dialogue_state.py`](../src/generation/dialogue_state.py)
- Prompt boundary between conversation and evidence: [`_build_user_prompt`](../src/generation/answer_service.py)
- Conversation lookup and request preparation: [`prepare_request_with_conversation_context`](../src/api/routes/ask.py)
- Exact automated service-level regression: [`test_dialogue_followup_api.py`](../tests/test_dialogue_followup_api.py)

### 4:45-6:30 — Refusal and LLM bypass

Ask exactly:

> What is the company car policy?

Expected contract:

- the standard insufficient-knowledge answer;
- no inline citation markers;
- no source cards;
- `guardrails.refused=true`;
- `llm.model=null` and `timing.llm_ms=0` on the non-streaming API response.

Show the machine-readable evidence with a separate lexical request:

```bash
curl -fsS -X POST http://127.0.0.1:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is the company car policy?","retrieval_mode":"lexical","include_debug":true}' \
  | .venv/bin/python -m json.tool
```

The provider is constructed only after retrieval, context selection, and the pre-generation guardrail pass. A deterministic refusal therefore bypasses the LLM instead of paying for a model to restate that the domain is unsupported.

If this question follows an active security workflow, point out that it is independently inspected as a domain switch. The prior incident cannot launder the unrelated request into a supported answer, and the response still contains no citations or LLM call.

Code anchors:

- Explainable answerability signals: [`assess_answerability`](../src/generation/answerability.py)
- Score and answerability enforcement: [`check_pre_generation_guardrails`](../src/generation/guardrails.py)
- No-LLM refusal result: [`build_pre_generation_refusal_result`](../src/generation/answer_service.py)

### 6:30-9:15 — Evaluation evidence, including the failed holdout gate

Show only the reports that were actually produced in this release snapshot:

| Split | Supported / unsupported | Hit@1 | Hit@3 | Hit@5 | MRR | Gate |
|---|---:|---:|---:|---:|---:|---|
| Development | 30 / 10 | 0.7333 | 0.9000 | 0.9000 | 0.8000 | Passed `Hit@3 >= 0.85` |
| Holdout | 13 / 13 | 0.6154 | 0.7692 | 0.9231 | 0.7179 | **Failed** `Hit@3 >= 0.85` |

Reports:

- [Development lexical report](../data/evaluation/retrieval_eval_development_lexical_report.md)
- [Holdout lexical report](../data/evaluation/retrieval_eval_holdout_lexical_report.md)

Say explicitly:

> Hit@K and MRR use supported questions only. Unsupported questions are diagnostics and never improve or dilute those ranking metrics. The holdout result is weaker and fails the configured Hit@3 gate; that is a useful generalization finding, not a passing result. Qdrant and limited vector/hybrid runtime paths were live-validated, but no current vector, hybrid, or answer-evaluation report is claimed because the split benchmarks and supported external-LLM runs were not completed.

Also clarify that `unsupported_nonempty_retrieval_rate=1.0` is not an answer failure. A ranker can always return nearest chunks; the answerability and guardrail layers decide whether any of them can support an answer. Retrieval-only evaluation cannot prove aggregate refusal or LLM-bypass behavior.

Code anchors:

- Strict dataset validation and split selection: [`dataset.py`](../src/evaluation/dataset.py)
- Supported-only denominators and answer contracts: [`metrics.py`](../src/evaluation/metrics.py)
- Report provenance and quality gates: [`run_eval.py`](../src/evaluation/run_eval.py)

### 9:15-10:45 — Architecture choices and limitations

Summarize the pipeline:

> PDF manifest → page-aware chunks → optional server-owned follow-up resolution → lexical and optional vector candidates → optional RRF fusion → deterministic post-ranking → bounded context → answerability and score guardrails → OpenAI-compatible generation → citation validation → final SSE events → atomic FastAPI persistence and Streamlit rendering.

Name the most important limitations without softening them:

- four internal documents are synthetic demo material;
- rule-based intent, post-ranking, and answerability can be brittle under domain drift;
- dialogue extraction and domain-switch checks are deliberately narrow and rule-based; they are not general conversational understanding;
- Qdrant infrastructure passed live validation, but vector/hybrid benchmark claims are withheld because those evaluations did not run;
- API handlers execute synchronous retrieval, LLM, and SQLite work in the request path, which is demo-scale concurrency;
- there is no user authentication, document ACL enforcement, or tenant isolation;
- SQLite is local demo persistence, not a multi-node production store;
- citation-marker validation is not claim-level entailment verification.

For streaming dialogue turns, model deltas are buffered until citation validation and post-generation guardrails produce the final answer. The API persists the ask run, original user message, final assistant message, citations, and dialogue transition together only after `answer_final`. A failed or cancelled stream does not advance the task or persist partial conversation messages; it emits empty source state and an error, preventing partial text from being mistaken for a completed action.

### 10:45-11:30 — Close

End with:

> The defensible result is a tested, inspectable RAG prototype with real local lexical evaluation, a live-validated Qdrant/API refusal path, explicit refusal behavior, source traceability, and a real Chrome startup/configuration smoke. The holdout miss, missing vector/hybrid benchmarks, and incomplete supported-answer browser/external-LLM checks remain visible. The next production steps are real internal content and permissions, complete vector/hybrid retrieval evaluation, human and entailment evaluation, asynchronous or worker-based execution, and production persistence.

## Recovery paths

Use the first applicable recovery path; do not improvise a success claim.

### Qdrant readiness fails

Keep the API and UI in `lexical` mode. Demonstrate the supported path only if the LLM works, then show the real lexical reports. Skip vector and hybrid requests and say why.

### The LLM is unavailable or misconfigured

Do not show a fake supported answer. Demonstrate the company-car refusal in lexical mode because it bypasses the LLM, then show local retrieval and reports:

```bash
.venv/bin/python -m src.retrieval.lexical_search \
  'I lost my laptop. What should I do?' --debug
.venv/bin/python -m src.evaluation.run_eval \
  --mode retrieval --split development --retrieval-mode lexical \
  --output-base /tmp/comtrade-demo-development-lexical --strict
```

### The API or UI cannot start

Use the same lexical CLI and the checked-in reports. Separate “the offline retrieval path is verified” from “the end-to-end UI was not verified in this environment.”

### A source PDF does not open in the browser

Verify the allowlisted backend endpoint without exposing a local path:

```bash
curl -I http://127.0.0.1:8000/sources/int_internal_security_escalation_matrix/pdf
```

Explain that browser page jumping depends on the local PDF viewer. A successful `HEAD` response verifies the serving contract, not the browser's rendering behavior.
