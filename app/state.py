from __future__ import annotations

import os
from collections.abc import MutableMapping
from typing import Any


DEFAULT_API_BASE_URL = "http://localhost:8000"


def ensure_state(state: MutableMapping[str, Any]) -> None:
    state.setdefault("messages", [])
    state.setdefault("latest_ask_run_id", None)
    state.setdefault("conversation_id", None)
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
    state.setdefault("request_detail", None)


def _configured_api_base_url() -> str:
    configured = os.environ.get("API_BASE_URL", "").strip()
    return configured or DEFAULT_API_BASE_URL


def clear_chat(state: MutableMapping[str, Any]) -> None:
    state["messages"] = []
    state["latest_ask_run_id"] = None
    state["request_detail"] = None


def start_new_conversation(state: MutableMapping[str, Any]) -> None:
    clear_chat(state)
    state["conversation_id"] = None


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
