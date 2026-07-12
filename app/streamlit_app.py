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
    clear_chat,
    ensure_state,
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
    st.caption("Answers from internal IT, company security, and public reference docs with citations.")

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
        st.text_input("API base URL", key="api_base_url")
        health = api_client.get_health(st.session_state["api_base_url"])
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
        else:
            st.error(health.error or "API unavailable")

        stats = api_client.get_stats(st.session_state["api_base_url"])
        if stats.ok:
            st.metric("Ask runs", stats.data.get("ask_runs_total", 0))
            st.caption(
                f"Avg latency: {_value(stats.data.get('average_total_latency_ms'))} ms"
            )
            mode_counts = stats.data.get("retrieval_mode_counts") or {}
            if mode_counts:
                st.caption(
                    "Retrieval modes: "
                    + ", ".join(f"{mode}={count}" for mode, count in mode_counts.items())
                )
            st.caption(f"Refusals: {stats.data.get('guardrail_refusal_count', 0)}")

        st.selectbox("Retrieval mode", ["hybrid", "vector", "lexical"], key="retrieval_mode")
        with st.expander("Advanced filters", expanded=False):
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
        st.caption(f"Conversation ID: {_value(st.session_state.get('conversation_id'))}")
        if st.button("New conversation"):
            start_new_conversation(st.session_state)
            st.rerun()
        if st.button("Clear chat"):
            clear_chat(st.session_state)
            st.rerun()

        st.caption("Answers are grounded in the knowledge base and may refuse unsupported questions.")


def _handle_prompt(prompt: str) -> None:
    _ensure_conversation()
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
        status_placeholder = st.empty()
        answer_placeholder = st.empty()
        message = st.session_state["messages"][assistant_index]

        for event in stream_ask(st.session_state["api_base_url"], payload):
            event_name = event.get("event")
            data = event.get("data", {})
            apply_stream_event_to_assistant_message(st.session_state, assistant_index, event)
            message = st.session_state["messages"][assistant_index]
            if event_name == "status":
                status_placeholder.info(data.get("message", "Working..."))
            elif event_name == "sources":
                continue
            elif event_name == "answer_delta":
                answer_placeholder.markdown(str(message.get("content", "")) + " |")
            elif event_name == "answer_final":
                answer_placeholder.markdown(str(message.get("content", "")))
            elif event_name == "done":
                status_placeholder.empty()
            elif event_name == "error":
                status_placeholder.empty()
                error_message = str(
                    message.get("content", "Answer generation failed.")
                )
                answer_placeholder.markdown(error_message)
                st.error(error_message)
                break

        if not str(message.get("content", "")).strip():
            message["content"] = "No answer was returned."
            answer_placeholder.markdown(message["content"])

        _render_assistant_controls(message, assistant_index)


def _ensure_conversation() -> None:
    if st.session_state.get("conversation_id"):
        return
    result = api_client.create_conversation(
        st.session_state["api_base_url"],
        title="Streamlit session",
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

    components.render_source_cards(
        st.session_state["api_base_url"],
        list(message.get("citations", [])),
        debug_enabled=bool(st.session_state["show_retrieved_chunks"]),
        debug_payload=dict(message.get("debug", {})),
    )

    ask_run_id = message.get("ask_run_id")
    key_suffix = str(ask_run_id or index).replace("-", "_")
    components.render_feedback_controls(
        st.session_state["api_base_url"],
        st.session_state,
        ask_run_id,
        key_prefix=f"feedback_{key_suffix}",
        message=message,
    )
    components.render_request_form(
        st.session_state["api_base_url"],
        st.session_state,
        ask_run_id,
        key_prefix=f"request_{key_suffix}",
    )


def _value(value: Any) -> str:
    if value in (None, ""):
        return "n/a"
    return str(value)


if __name__ == "__main__":
    main()
