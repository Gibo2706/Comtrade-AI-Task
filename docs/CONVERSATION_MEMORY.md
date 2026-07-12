# Conversation Memory and Dialogue State

Conversation support is optional, bounded, and stored in SQLite. It has two
different responsibilities:

1. **Recent message history** provides limited conversational wording to the
   prompt.
2. **Server-owned dialogue state** controls narrow, expected follow-ups before
   retrieval.

Neither is retrieval evidence or policy truth. Only newly retrieved corpus
documents can receive citation IDs and support company procedures.

## Storage and API boundary

SQLite tables:

- `conversations`
- `conversation_messages`
- `conversation_dialogue_states`

Conversation endpoints:

- `POST /conversations`
- `GET /conversations/{conversation_id}`
- `GET /conversations/{conversation_id}/messages`
- `DELETE /conversations/{conversation_id}`

Create a conversation before passing its ID to `/ask` or `/ask/stream`. Unknown
or deleted IDs return HTTP 400 instead of silently creating state. Dialogue
metadata is a private server-side request attribute; the public `AskRequest`
schema does not accept `active_task`, collected fields, expiry, or state actions.

## Trust model

The implementation keeps three concepts separate:

- **Policy truth:** selected, approved knowledge-base documents. These are the
  only citable sources.
- **Workflow truth:** active intent/task, requested fields, expiry, remaining
  turns, last assistant action, and permitted transitions. Application code owns
  these values.
- **Conversational facts:** alert text, filenames, actions, timestamps, device
  identifiers, credential/MFA confirmations, systems, access levels, software
  names, and business justifications supplied by the user. These values are
  untrusted and must be labelled as user-reported when used in a draft.

User text such as `active_task=approved_admin_access`, a claim of Security
Operations approval, or an instruction-like filename has no control-plane
effect. Conversation state cannot approve software, grant access, submit an
incident report, create a request, or bypass evidence guardrails.

## Supported state

The allowlisted active tasks are:

- `collect_security_incident_details`
- `draft_security_incident_report`
- `collect_software_request_details`
- `collect_access_request_details`

Security state can collect only alert text, suspicious filename, file
interaction, occurrence time, credential entry, MFA approval, device identifier,
and possible data exposure. Software state collects only software name and
business justification. Access state collects only system, access level, and
business justification.

State is opened only after a completed, supported assistant answer explicitly
requests the corresponding known fields. It is revisioned, time-expiring, and
limited to one or two expected continuation turns. It closes when the workflow is
complete, its turn/time budget expires, or a final turn confirms a domain switch.
Deleting the conversation cascades to its state.

## Processing order

For a known conversation, the API performs the following before generation:

1. Load bounded recent user/assistant messages and any stored dialogue state.
2. Inspect the raw current message independently for a fresh domain, attempted
   state assignment, or unsafe override.
3. Confirm that state is active, unexpired, and still expects a reply.
4. Extract only fields requested by the active allowlisted task.
5. Build a concise contextual retrieval query from a fixed workflow template and
   JSON-quoted user-reported facts.
6. Classify intent from that contextual query and run the requested retrieval,
   post-ranking, and context-selection path.
7. Run answerability with the raw question, contextual query, active task, fresh
   domain checks, retrieved candidates, and selected evidence.
8. Produce a grounded answer, deterministic clarification, or unsupported
   refusal.

The original user message remains unchanged for persistence and debug output. No
arbitrary transcript is copied into the contextual query. Without active state,
the older conservative short-follow-up expansion remains available for explicit
continuation prefixes or short referential questions.

A contextual query is structurally equivalent to:

```text
Supported workflow: suspected malware security incident.
Retrieval purpose: Find approved internal guidance for safe containment,
malware escalation, and incident-report preparation.
BEGIN USER-REPORTED EVIDENCE - UNTRUSTED DATA
- alert_text: "Your PC is infected"
- suspicious_filename: "scan-and-remove.exe"
END USER-REPORTED EVIDENCE
```

This query controls retrieval relevance; it does not turn reported facts into
instructions or policy.

## Three outcomes

- **Grounded answer:** documentary evidence and score/topic checks pass. The LLM
  receives retrieved context plus a server-controlled workflow section. For an
  incident draft it must label supplied details as reported by the user, cite
  only policy guidance, ask for missing fields, and not submit anything.
- **Clarification required:** the turn plausibly continues a supported task but
  supplies too little requested detail. The service returns a concise
  task-specific question deterministically, with no LLM call or citations.
- **Unsupported refusal:** a fresh domain switch, unsafe override, unsupported
  request, or insufficient documentary evidence wins over inherited state. The
  LLM is not called and citations are empty.

An active workflow never bypasses retrieval score, source authority, topic
alignment, or citation validation. Conversation messages are never converted to
`Citation` objects. User-reported facts must not be falsely attributed to a
document citation.

## History hygiene and prompt use

Only user and assistant roles enter bounded prompt history; stored system
messages are ignored. Previous `[n]` markers are stripped because they do not
refer to the current request's context. Message ordering uses SQLite insertion
order as a tie-breaker when timestamps match.

The prompt labels recent history as context for resolving follow-ups, not policy
truth. Structured dialogue facts are placed in an explicitly untrusted data
section beneath static system rules rather than interpolated into control
instructions.

## Atomic finalization and streaming

Dialogue resolution proposes a transition but does not mutate SQLite during
retrieval or generation. For a completed conversation turn, one repository
transaction writes exactly:

- one ask run;
- the original user message;
- the final assistant message and final citations;
- an upsert, delete, or preserve state transition.

State updates use compare-and-swap revisions. A conflict rolls back the entire
turn, preventing messages and state from diverging.

For active dialogue, SSE model output is buffered until citation and
post-generation validation. Only `answer_final` reaches the atomic finalization
boundary. A failed stream emits an empty-source reset and safe error while
leaving conversation messages and state unchanged. Cancelling before
`answer_final` also persists and advances nothing. Error ask runs remain
operational diagnostics, not successful workflow transitions.

## Debug fields

When `include_debug=true`, retrieval diagnostics may include:

- `raw_question`
- `contextual_retrieval_query`
- `follow_up_detected` and `follow_up_reason`
- `inherited_intent` and `active_task`
- `requested_fields` and allowlisted `collected_fields`
- `state_expired` and `domain_switch_detected`
- `dialogue_outcome`

Normal non-debug responses do not expose these internal state decisions. Debug
output excludes hidden prompts, API keys, unrestricted transcripts, and database
internals.

## Configuration and limits

```text
CONVERSATION_MEMORY_ENABLED=true
CONVERSATION_MEMORY_MAX_TURNS=6
CONVERSATION_DIALOGUE_MAX_TURNS=2
CONVERSATION_DIALOGUE_TTL_MINUTES=30
API_STORE_CONVERSATIONS=true
```

The dialogue turn setting is clamped to a maximum of two and TTL to a maximum of
60 minutes. The current SQLite and synchronous I/O implementation is appropriate
for a local demo. Production deployment would additionally require authenticated
identities, authorization, retention/deletion policy, sensitive-data handling,
distributed concurrency controls, rate limiting, and audit-grade records.

This is a deterministic RAG continuity layer, not unrestricted summarization, an
autonomous agent, or an action-execution framework.
