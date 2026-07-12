from __future__ import annotations

import os
import re
from collections.abc import MutableMapping
from typing import Any


DEFAULT_API_BASE_URL = "http://localhost:8000"
WELCOME_MESSAGE = (
    "Hi! I'm your virtual IT & Security assistant. I can answer questions from the "
    "approved knowledge base, explain internal procedures, and help with security, "
    "access, software, and support topics. How can I help?"
)
CONVERSATION_TITLE_MAX_LENGTH = 60


def ensure_state(state: MutableMapping[str, Any]) -> None:
    state.setdefault("conversation_id", None)
    if not state.get("messages"):
        state["messages"] = _initial_messages()
    state.setdefault("latest_ask_run_id", None)
    state.setdefault("api_base_url", _configured_api_base_url())
    state.setdefault("retrieval_mode", "hybrid")
    state.setdefault("filter_topic", "")
    state.setdefault("filter_confidentiality", "")
    state.setdefault("filter_source_type", "")
    state.setdefault("filter_subtopic", "")
    state.setdefault("filter_authority_rank_lte", 0)
    state.setdefault("include_debug", False)
    state.setdefault("concise_answers", True)
    state.setdefault("show_retrieved_chunks", False)
    state.setdefault("max_chunks", 3)
    state.setdefault("max_context_chars", 7000)
    state.setdefault("submitted_feedback", set())


def _configured_api_base_url() -> str:
    configured = os.environ.get("API_BASE_URL", "").strip()
    return configured or DEFAULT_API_BASE_URL


def clear_chat(state: MutableMapping[str, Any]) -> None:
    """Reset to a genuinely new chat instead of hiding server-side history."""

    start_new_conversation(state)


def start_new_conversation(state: MutableMapping[str, Any]) -> None:
    state["messages"] = _initial_messages()
    state["latest_ask_run_id"] = None
    state["conversation_id"] = None


def load_conversation(
    state: MutableMapping[str, Any],
    conversation_id: str,
    stored_messages: list[dict[str, Any]],
) -> None:
    messages: list[dict[str, Any]] = []
    latest_ask_run_id: str | None = None
    submitted_feedback = state.setdefault("submitted_feedback", set())

    for stored_message in stored_messages:
        role = str(stored_message.get("role") or "").strip().lower()
        content = str(stored_message.get("content") or "").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        if role == "user":
            messages.append({"role": "user", "content": content})
            continue

        ask_run_id_value = stored_message.get("ask_run_id")
        ask_run_id = str(ask_run_id_value) if ask_run_id_value else None
        assistant_message = _assistant_message(
            content,
            ask_run_id=ask_run_id,
            citations=_dict_list(stored_message.get("citations")),
            timing=_dict_value(stored_message.get("timing")),
        )
        assistant_message["feedback_submitted"] = bool(
            ask_run_id and ask_run_id in submitted_feedback
        )
        messages.append(assistant_message)
        if ask_run_id:
            latest_ask_run_id = ask_run_id

    state["messages"] = messages or _initial_messages()
    state["conversation_id"] = conversation_id
    state["latest_ask_run_id"] = latest_ask_run_id


def conversation_title(prompt: str) -> str:
    compact = re.sub(r"\s+", " ", prompt).strip()
    if len(compact) <= CONVERSATION_TITLE_MAX_LENGTH:
        return compact
    return f"{compact[: CONVERSATION_TITLE_MAX_LENGTH - 1].rstrip()}…"


def append_user_message(state: MutableMapping[str, Any], content: str) -> None:
    state["messages"].append({"role": "user", "content": content})


def start_assistant_message(state: MutableMapping[str, Any]) -> int:
    state["messages"].append(_assistant_message(""))
    return len(state["messages"]) - 1


def append_assistant_message(
    state: MutableMapping[str, Any],
    content: str,
    *,
    ask_run_id: str | None = None,
    citations: list[dict[str, Any]] | None = None,
    timing: dict[str, Any] | None = None,
    debug: dict[str, Any] | None = None,
) -> None:
    state["messages"].append(
        _assistant_message(
            content,
            ask_run_id=ask_run_id,
            citations=citations,
            timing=timing,
            debug=debug,
        )
    )
    state["latest_ask_run_id"] = ask_run_id


def apply_stream_event_to_assistant_message(
    state: MutableMapping[str, Any],
    message_index: int,
    event: dict[str, Any],
) -> None:
    message = state["messages"][message_index]
    event_name = event.get("event")
    data = event.get("data", {})
    if event_name == "sources":
        message["citations"] = list(data.get("citations", []))
    elif event_name == "answer_delta":
        message["content"] = f"{message.get('content', '')}{data.get('text', '')}"
    elif event_name == "answer_final":
        message["content"] = str(data.get("text", ""))
        if data.get("conversation_id"):
            state["conversation_id"] = str(data["conversation_id"])
        if "citations" in data:
            message["citations"] = list(data.get("citations", []))
        if "used_citation_ids" in data:
            message["used_citation_ids"] = list(data.get("used_citation_ids", []))
    elif event_name == "final_sources":
        message["citations"] = list(data.get("citations", []))
        message["used_citation_ids"] = list(data.get("used_citation_ids", []))
    elif event_name == "done":
        ask_run_id = data.get("ask_run_id")
        message["ask_run_id"] = str(ask_run_id) if ask_run_id else None
        if data.get("conversation_id"):
            state["conversation_id"] = str(data["conversation_id"])
        message["timing"] = dict(data.get("timing", {}))
        message["status"] = data.get("status")
        if "citations" in data:
            message["citations"] = list(data.get("citations", []))
        if "used_citation_ids" in data:
            message["used_citation_ids"] = list(data.get("used_citation_ids", []))
        state["latest_ask_run_id"] = message["ask_run_id"]
    elif event_name == "error":
        message["content"] = str(data.get("message") or "Answer generation failed.")
        message["status"] = "error"
        message["citations"] = []
        message["used_citation_ids"] = []


def mark_feedback_submitted(state: MutableMapping[str, Any], ask_run_id: str) -> None:
    submitted = state.setdefault("submitted_feedback", set())
    submitted.add(ask_run_id)
    for message in state.get("messages", []):
        if message.get("ask_run_id") == ask_run_id:
            message["feedback_submitted"] = True


def feedback_was_submitted(state: MutableMapping[str, Any], ask_run_id: str) -> bool:
    return ask_run_id in state.setdefault("submitted_feedback", set())


def _assistant_message(
    content: str,
    *,
    ask_run_id: str | None = None,
    citations: list[dict[str, Any]] | None = None,
    timing: dict[str, Any] | None = None,
    debug: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": content,
        "ask_run_id": ask_run_id,
        "citations": citations or [],
        "timing": timing or {},
        "debug": debug or {},
        "used_citation_ids": [],
        "feedback_submitted": False,
    }


def _initial_messages() -> list[dict[str, Any]]:
    message = _assistant_message(WELCOME_MESSAGE)
    message["is_intro"] = True
    return [message]


def _dict_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [dict(item) for item in value if isinstance(item, dict)]


def _dict_value(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}
