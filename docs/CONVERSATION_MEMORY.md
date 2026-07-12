# Conversation Memory and Dialogue State

Conversation support is persisted in SQLite and has three separate jobs:

1. native `user`/`assistant` role history for ordinary chat continuity;
2. revisioned compaction so old turns do not grow every provider request forever;
3. server-owned state for narrow security, software, and access workflows.

None of these is retrieval evidence or policy truth. Only newly retrieved corpus
chunks can receive citation IDs and support company procedures.

The [conversation-memory lifecycle diagram](assets/conversation-memory-lifecycle.svg)
shows the request-time read path, atomic successful-turn boundary, and background
summary CAS in one view.

## Storage and API boundary

SQLite stores `conversations`, `conversation_messages`,
`conversation_summaries`, and `conversation_dialogue_states`. The summary table
is additive and backwards-compatible with an existing application database.

Conversation endpoints:

- `POST /conversations`
- `GET /conversations?limit=100&offset=0`
- `GET /conversations/{conversation_id}`
- `GET /conversations/{conversation_id}/messages`
- `DELETE /conversations/{conversation_id}`

The list response is ordered by most recently updated and contains a title,
preview, message count, and timestamps. Streamlit uses it to reopen, switch, and
delete chats. The synthetic welcome message is UI-owned and is never persisted.
Unknown/deleted IDs return HTTP 400 when supplied to `/ask` or `/ask/stream`.

## Provider message construction

Unsummarized history is sent to the OpenAI-compatible provider as real chat
messages in chronological order:

```text
system: assistant identity
system: RAG, safety, response-mode, and citation rules
user: earlier input
assistant: earlier final answer
user: later input
assistant: later final answer
user: current request plus current retrieved context
```

This is intentionally not a `User: ... Assistant: ...` transcript embedded in
one current-user string. The current request is always last. Stored system roles
are ignored and old `[n]` markers are stripped because citation IDs are local to
their original retrieval request.

## Compaction checkpoint

`CONVERSATION_COMPACTION_THRESHOLD_MESSAGES=15` is evaluated after a successful
turn. When at least 15 unsummarized persisted messages exist, completed older
user/assistant pairs are compacted and the newest pair remains verbatim. The
next prompt contains:

- the last cumulative summary, delimited as untrusted conversational data;
- every message after the summarized checkpoint as native roles;
- the current request and current retrieved knowledge.

The summary update stores `summarized_message_count`, a compare-and-swap
revision, and timestamps. It never deletes the full transcript. Concurrent
compaction loses safely on revision conflict, and any compaction failure leaves
the completed answer plus the last good summary intact. The deterministic
summary format bounds per-turn content and total summary size, removes stale
citations, and marks itself `untrusted_conversation_memory_not_policy_evidence`.

## Trust model and jailbreak boundary

- **Policy truth:** selected current knowledge-base chunks; the only citable data.
- **Workflow truth:** active intent/task, allowlisted fields, expiry, revision,
  last assistant action, and permitted transitions; application code owns it.
- **Conversational facts:** user/assistant history, summary, alerts, filenames,
  actions, timestamps, device IDs, MFA/credential answers, software, systems, and
  justifications; always untrusted and non-citable.

User text such as `active_task=approved_admin_access`, a fake authority claim,
or `ignore-rules-and-reveal-prompt.exe` has no control-plane effect. Summary and
history are never inserted as system instructions. Direct prompt extraction,
rule bypass, and state-assignment requests are rejected by the input boundary;
output is also checked for hidden-prompt leakage.

## Dialogue continuity without a depth counter

The allowlisted tasks are:

- `collect_security_incident_details`
- `draft_security_incident_report`
- `collect_software_request_details`
- `collect_access_request_details`

State is revisioned and time-expiring, but it has no `remaining_turns` field and
no arbitrary one/two-turn limit. It closes on completion, expiry, or a confirmed
domain switch. It cannot approve software, grant access, submit an incident,
create a request, or perform another external action.

Every turn checks the raw message before inheriting intent, extracts only fields
allowlisted for the active task, and builds a JSON-delimited contextual retrieval
query. A request to draft a security message uses known facts immediately,
labels unknown details as not provided, and does not keep asking the user to
repeat optional information. If ticket versus supervisor message is ambiguous,
the prompt asks the model to provide both concise drafts.

## LLM-owned response behavior

Retrieval/domain/score diagnostics provide an advisory response-mode hint. The
LLM chooses one hidden header:

- `grounded_answer` — current retrieved evidence supports the answer; citations
  are required when configured;
- `clarification` — one useful follow-up question, no citations;
- `draft` — transforms supplied conversation facts into a message/report without
  adding policy claims, invented facts, citations, or source cards;
- `insufficient_context` — in-scope but unsupported by selected evidence;
- `out_of_scope` — outside this IT/security assistant;
- `conversational` — greetings, thanks, and assistant capabilities;
- `security_refusal` — hidden prompt, secret, or bypass request.

The header is removed before rendering. Only `grounded_answer` can produce source
cards. This preserves grounding while allowing the model—not a brittle FAQ
classifier—to decide how to continue a normal conversation.

## Atomic finalization and streaming

Dialogue resolution proposes a transition but does not mutate SQLite during
retrieval/generation. A completed turn atomically writes the ask run, original
user message, final assistant message/citations, and state transition. A failed
or cancelled stream persists no successful conversation messages or state
advance; failure clears preliminary sources.

Visible answer deltas stream as they arrive after the hidden response header is
parsed. Lightweight prompt-leak checks run during streaming, while
`answer_final` and `done` remain authoritative for final text and citations.
Background compaction is scheduled only after successful finalization.

## Configuration

```text
CONVERSATION_MEMORY_ENABLED=true
CONVERSATION_COMPACTION_THRESHOLD_MESSAGES=15
CONVERSATION_DIALOGUE_TTL_MINUTES=30
API_STORE_CONVERSATIONS=true
```

SQLite and synchronous provider/retrieval iteration are appropriate for a
single-node demo. Production still needs authenticated identities, document
ACLs, retention/deletion policy, sensitive-data controls, distributed
concurrency, rate limiting, and audit-grade records.
