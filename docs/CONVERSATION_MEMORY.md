# Conversation Memory

Conversation memory is optional and stored in SQLite.

Tables:

- `conversations`
- `conversation_messages`

API endpoints:

- `POST /conversations`
- `GET /conversations/{conversation_id}`
- `GET /conversations/{conversation_id}/messages`
- `DELETE /conversations/{conversation_id}`

When `conversation_id` is provided to `/ask` or `/ask/stream`, the API stores user and assistant messages and includes recent turns in the prompt as:

```text
Conversation context for resolving follow-ups, not a source of policy truth
```

Conversation memory helps with short follow-up questions, but all policy and procedure facts must still come from retrieved documents. Conversation memory is never cited.

Configuration:

```text
CONVERSATION_MEMORY_ENABLED=true
CONVERSATION_MEMORY_MAX_TURNS=6
```
