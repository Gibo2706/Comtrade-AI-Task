from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import api_client, components
from app.sse_client import stream_ask
from app.state import (
    apply_stream_event_to_assistant_message,
    append_user_message,
    conversation_title,
    ensure_state,
    load_conversation,
    start_new_conversation,
    start_assistant_message,
)


def main() -> None:
    st.set_page_config(
        page_title="Enterprise IT & Security Knowledge Assistant",
        page_icon=None,
        layout="wide",
    )
    ensure_state(st.session_state)

    _render_sidebar()
    st.title("Enterprise IT & Security Knowledge Assistant")
    st.caption(
        "Chat-first IT & Security help with knowledge-base sources when valid citations are available."
    )

    for index, message in enumerate(st.session_state["messages"]):
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant":
                _render_assistant_controls(message, index)

    prompt = st.chat_input("Ask an IT or security question")
    if prompt:
        _handle_prompt(prompt)


def _render_sidebar() -> None:
    with st.sidebar:
        st.subheader("Conversations")
        if st.button("＋ New chat", type="primary", use_container_width=True):
            start_new_conversation(st.session_state)
            st.rerun()

        health = api_client.get_health(st.session_state["api_base_url"])
        if health.ok:
            conversations = api_client.list_conversations(
                st.session_state["api_base_url"],
                limit=100,
                offset=0,
            )
            _render_conversation_history(conversations)
        else:
            st.caption("Saved conversations are unavailable while the API is offline.")

        st.divider()
        with st.expander("Settings & diagnostics", expanded=False):
            st.text_input("API base URL", key="api_base_url")
            _render_health(health)

            if health.ok:
                stats = api_client.get_stats(st.session_state["api_base_url"])
                _render_stats(stats)

            st.selectbox(
                "Retrieval mode",
                ["hybrid", "vector", "lexical"],
                key="retrieval_mode",
            )
            st.caption("Retrieval filters")
            st.text_input("Topic", key="filter_topic")
            st.text_input("Confidentiality", key="filter_confidentiality")
            st.text_input("Source type", key="filter_source_type")
            st.text_input("Subtopic", key="filter_subtopic")
            st.number_input(
                "Authority rank <= (0 disables)",
                min_value=0,
                max_value=10,
                step=1,
                key="filter_authority_rank_lte",
            )
            st.toggle("Include debug", key="include_debug")
            st.toggle("Concise answers", key="concise_answers")
            st.toggle("Show retrieved chunks", key="show_retrieved_chunks")
            st.slider("Max chunks", min_value=1, max_value=12, key="max_chunks")
            st.slider(
                "Max context chars",
                min_value=1000,
                max_value=30000,
                step=500,
                key="max_context_chars",
            )

        st.caption(
            "The LLM decides how to respond; validated sources appear when available."
        )


def _render_conversation_history(result: api_client.ApiResult) -> None:
    if not result.ok:
        st.caption(result.error or "Conversation history is unavailable.")
        return

    conversations = result.data.get("conversations", [])
    if not isinstance(conversations, list) or not conversations:
        st.caption("No saved conversations yet.")
        return

    active_id = str(st.session_state.get("conversation_id") or "")
    for conversation in conversations:
        if not isinstance(conversation, dict) or not conversation.get("id"):
            continue
        conversation_id = str(conversation["id"])
        label = components.conversation_label(conversation)
        message_count = _int_value(conversation.get("message_count"))
        select_column, delete_column = st.columns([5, 1])
        if select_column.button(
            label,
            key=f"select_conversation_{conversation_id}",
            help=f"{message_count} stored messages",
            type="primary" if conversation_id == active_id else "secondary",
            use_container_width=True,
        ):
            _load_conversation(conversation_id)
        if delete_column.button(
            "🗑",
            key=f"delete_conversation_{conversation_id}",
            help=f"Delete {label}",
            use_container_width=True,
        ):
            _delete_conversation(conversation_id)


def _render_health(health: api_client.ApiResult) -> None:
    if health.ok:
        st.success(f"API {health.data.get('status', 'ok')}")
        st.caption(
            " | ".join(
                [
                    f"Qdrant: {health.data.get('qdrant', 'unknown')}",
                    f"DB: {health.data.get('database', 'unknown')}",
                    f"Streaming: {health.data.get('streaming', 'unknown')}",
                ]
            )
        )
        return
    st.error(health.error or "API unavailable")


def _render_stats(stats: api_client.ApiResult) -> None:
    if not stats.ok:
        st.caption(stats.error or "Statistics are unavailable.")
        return
    st.metric("Ask runs", stats.data.get("ask_runs_total", 0))
    st.caption(f"Avg latency: {_value(stats.data.get('average_total_latency_ms'))} ms")
    mode_counts = stats.data.get("retrieval_mode_counts") or {}
    if mode_counts:
        st.caption(
            "Retrieval modes: "
            + ", ".join(f"{mode}={count}" for mode, count in mode_counts.items())
        )
    st.caption(f"Refusals: {stats.data.get('guardrail_refusal_count', 0)}")


def _load_conversation(conversation_id: str) -> None:
    result = api_client.get_conversation_messages(
        st.session_state["api_base_url"],
        conversation_id,
    )
    stored_messages = result.data.get("messages", []) if result.ok else []
    if not result.ok or not isinstance(stored_messages, list):
        st.error(result.error or "Conversation messages could not be loaded.")
        return
    load_conversation(st.session_state, conversation_id, stored_messages)
    st.rerun()


def _delete_conversation(conversation_id: str) -> None:
    result = api_client.delete_conversation(
        st.session_state["api_base_url"],
        conversation_id,
    )
    if not result.ok:
        st.error(result.error or "Conversation could not be deleted.")
        return
    if not bool(result.data.get("deleted")):
        st.warning("Conversation was already deleted.")
        return
    if str(st.session_state.get("conversation_id") or "") == conversation_id:
        start_new_conversation(st.session_state)
    st.rerun()


def _int_value(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _handle_prompt(prompt: str) -> None:
    _ensure_conversation(prompt)
    append_user_message(st.session_state, prompt)
    assistant_index = start_assistant_message(st.session_state)
    with st.chat_message("user"):
        st.markdown(prompt)

    payload = {
        "question": prompt,
        "conversation_id": st.session_state.get("conversation_id"),
        "retrieval_mode": st.session_state["retrieval_mode"],
        "filters": _active_filters(),
        "include_debug": bool(st.session_state["include_debug"]),
        "concise": bool(st.session_state["concise_answers"]),
        "max_chunks": int(st.session_state["max_chunks"]),
        "max_context_chars": int(st.session_state["max_context_chars"]),
    }

    with st.chat_message("assistant"):
        typing_placeholder = st.empty()
        status_placeholder = st.empty()
        answer_placeholder = st.empty()
        message = st.session_state["messages"][assistant_index]
        typing_visible = True
        stream_completed = False
        components.render_typing_indicator(typing_placeholder)

        for event in stream_ask(st.session_state["api_base_url"], payload):
            event_name = event.get("event")
            data = event.get("data", {})
            apply_stream_event_to_assistant_message(st.session_state, assistant_index, event)
            message = st.session_state["messages"][assistant_index]
            if event_name == "status":
                status_placeholder.caption(data.get("message", "Working..."))
            elif event_name == "sources":
                continue
            elif event_name == "answer_delta":
                if typing_visible:
                    typing_placeholder.empty()
                    typing_visible = False
                status_placeholder.empty()
                answer_placeholder.markdown(str(message.get("content", "")) + " |")
            elif event_name == "answer_final":
                if typing_visible:
                    typing_placeholder.empty()
                    typing_visible = False
                status_placeholder.empty()
                answer_placeholder.markdown(str(message.get("content", "")))
            elif event_name == "done":
                typing_placeholder.empty()
                status_placeholder.empty()
                stream_completed = True
            elif event_name == "error":
                typing_placeholder.empty()
                status_placeholder.empty()
                error_message = str(
                    message.get("content", "Answer generation failed.")
                )
                answer_placeholder.markdown(error_message)
                st.error(error_message)
                break

        typing_placeholder.empty()
        if not str(message.get("content", "")).strip():
            message["content"] = "No answer was returned."
            answer_placeholder.markdown(message["content"])

        _render_assistant_controls(message, assistant_index)
        if stream_completed:
            st.rerun()


def _ensure_conversation(prompt: str) -> None:
    if st.session_state.get("conversation_id"):
        return
    result = api_client.create_conversation(
        st.session_state["api_base_url"],
        title=conversation_title(prompt),
    )
    if result.ok and result.data.get("id"):
        st.session_state["conversation_id"] = str(result.data["id"])
    else:
        st.warning(result.error or "Could not create conversation; continuing without memory.")


def _active_filters() -> dict[str, Any] | None:
    filters: dict[str, Any] = {}
    for state_key, api_key in (
        ("filter_topic", "topic"),
        ("filter_confidentiality", "confidentiality"),
        ("filter_source_type", "source_type"),
        ("filter_subtopic", "subtopic"),
    ):
        value = str(st.session_state.get(state_key) or "").strip()
        if value:
            filters[api_key] = value
    authority_rank = int(st.session_state.get("filter_authority_rank_lte") or 0)
    if authority_rank > 0:
        filters["authority_rank_lte"] = authority_rank
    return filters or None


def _render_assistant_controls(message: dict[str, Any], index: int) -> None:
    timing_caption = components.format_timing_caption(dict(message.get("timing", {})))
    if timing_caption:
        st.caption(timing_caption)

    ask_run_id = message.get("ask_run_id")
    key_suffix = str(ask_run_id or index).replace("-", "_")
    citations = list(message.get("citations", []))
    source_column, feedback_column, _ = st.columns([1, 1, 6])
    if citations and source_column.button(
        "Sources",
        key=f"show_sources_{key_suffix}",
        help="Open the sources used for this answer",
        icon=":material/library_books:",
        type="tertiary",
    ):
        _show_sources_dialog(message)
    if ask_run_id and feedback_column.button(
        "Feedback",
        key=f"show_feedback_{key_suffix}",
        help="Rate this answer or leave a comment",
        icon=":material/rate_review:",
        type="tertiary",
    ):
        _show_feedback_dialog(message, key_suffix)

@st.dialog(
    "Sources used for this answer",
    width="large",
    icon=":material/library_books:",
)
def _show_sources_dialog(message: dict[str, Any]) -> None:
    components.render_source_cards(
        st.session_state["api_base_url"],
        list(message.get("citations", [])),
        debug_enabled=bool(st.session_state["show_retrieved_chunks"]),
        debug_payload=dict(message.get("debug", {})),
    )


@st.dialog(
    "Feedback",
    width="medium",
    icon=":material/rate_review:",
)
def _show_feedback_dialog(message: dict[str, Any], key_suffix: str) -> None:
    components.render_feedback_controls(
        st.session_state["api_base_url"],
        st.session_state,
        message.get("ask_run_id"),
        key_prefix=f"feedback_{key_suffix}",
        message=message,
    )


def _value(value: Any) -> str:
    if value in (None, ""):
        return "n/a"
    return str(value)


if __name__ == "__main__":
    main()
