from app import state


def test_ensure_state_sets_defaults(monkeypatch) -> None:
    monkeypatch.delenv("API_BASE_URL", raising=False)
    session = {}

    state.ensure_state(session)

    assert session["api_base_url"] == "http://localhost:8000"
    assert session["messages"][0]["role"] == "assistant"
    assert session["messages"][0]["content"] == state.WELCOME_MESSAGE
    assert session["messages"][0]["is_intro"] is True
    assert session["conversation_id"] is None
    assert session["retrieval_mode"] == "hybrid"
    assert session["max_chunks"] == 3
    assert session["submitted_feedback"] == set()


def test_ensure_state_uses_configured_api_base_url(monkeypatch) -> None:
    monkeypatch.setenv("API_BASE_URL", "  http://127.0.0.1:18000/  ")
    session = {}

    state.ensure_state(session)

    assert session["api_base_url"] == "http://127.0.0.1:18000/"


def test_append_messages_and_clear_chat() -> None:
    session = {}
    state.ensure_state(session)

    state.append_user_message(session, "Hello")
    state.append_assistant_message(
        session,
        "Answer",
        ask_run_id="ask-1",
        citations=[{"citation_id": 1}],
        timing={"total_ms": 10},
    )

    assert [message["role"] for message in session["messages"]] == [
        "assistant",
        "user",
        "assistant",
    ]
    assert session["latest_ask_run_id"] == "ask-1"
    assert session["messages"][2]["feedback_submitted"] is False

    session["conversation_id"] = "conv-1"
    state.clear_chat(session)

    assert session["messages"][0]["content"] == state.WELCOME_MESSAGE
    assert session["latest_ask_run_id"] is None
    assert session["conversation_id"] is None


def test_new_conversation_clears_chat_and_conversation_id() -> None:
    session = {}
    state.ensure_state(session)
    session["conversation_id"] = "conv-1"
    state.append_user_message(session, "Hello")

    state.start_new_conversation(session)

    assert session["messages"][0]["content"] == state.WELCOME_MESSAGE
    assert session["conversation_id"] is None


def test_load_conversation_hydrates_complete_assistant_metadata() -> None:
    session = {}
    state.ensure_state(session)
    session["submitted_feedback"].add("ask-1")

    state.load_conversation(
        session,
        "conv-1",
        [
            {"role": "system", "content": "Hidden compacted summary"},
            {"role": "user", "content": "What should I do?"},
            {
                "role": "assistant",
                "content": "Follow the process. [1]",
                "ask_run_id": "ask-1",
                "citations": [{"citation_id": 1, "doc_id": "doc-1"}],
                "timing": {"total_ms": 400},
            },
        ],
    )

    assert session["conversation_id"] == "conv-1"
    assert [message["role"] for message in session["messages"]] == [
        "user",
        "assistant",
    ]
    assistant = session["messages"][1]
    assert assistant["ask_run_id"] == "ask-1"
    assert assistant["citations"] == [{"citation_id": 1, "doc_id": "doc-1"}]
    assert assistant["timing"] == {"total_ms": 400}
    assert assistant["feedback_submitted"] is True
    assert session["latest_ask_run_id"] == "ask-1"


def test_load_empty_conversation_shows_intro() -> None:
    session = {}
    state.ensure_state(session)

    state.load_conversation(session, "conv-empty", [])

    assert session["conversation_id"] == "conv-empty"
    assert session["messages"][0]["content"] == state.WELCOME_MESSAGE


def test_conversation_title_is_compact_and_bounded() -> None:
    title = state.conversation_title("  How   can I request " + "new software " * 8)

    assert "  " not in title
    assert len(title) == state.CONVERSATION_TITLE_MAX_LENGTH
    assert title.endswith("…")


def test_feedback_submitted_tracking() -> None:
    session = {}
    state.ensure_state(session)

    assert state.feedback_was_submitted(session, "ask-1") is False
    state.append_assistant_message(session, "Answer", ask_run_id="ask-1")
    state.mark_feedback_submitted(session, "ask-1")
    assert state.feedback_was_submitted(session, "ask-1") is True
    assert session["messages"][-1]["feedback_submitted"] is True


def test_stream_events_update_current_assistant_message() -> None:
    session = {}
    state.ensure_state(session)
    message_index = state.start_assistant_message(session)

    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {"event": "sources", "data": {"citations": [{"citation_id": 1}]}},
    )
    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {"event": "answer_delta", "data": {"text": "Follow"}},
    )
    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {"event": "answer_delta", "data": {"text": " these steps"}},
    )
    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {"event": "answer_final", "data": {"text": "Follow these steps. [1]"}},
    )
    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {
            "event": "done",
            "data": {
                "ask_run_id": "ask-1",
                "conversation_id": "conv-1",
                "status": "success",
                "timing": {"total_ms": 12800},
            },
        },
    )

    message = session["messages"][message_index]
    assert message["content"] == "Follow these steps. [1]"
    assert message["citations"] == [{"citation_id": 1}]
    assert message["ask_run_id"] == "ask-1"
    assert message["timing"] == {"total_ms": 12800}
    assert session["latest_ask_run_id"] == "ask-1"
    assert session["conversation_id"] == "conv-1"


def test_answer_final_replaces_preliminary_citations() -> None:
    session = {}
    state.ensure_state(session)
    message_index = state.start_assistant_message(session)

    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {
            "event": "sources",
            "data": {"citations": [{"citation_id": 1}, {"citation_id": 2}]},
        },
    )
    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {
            "event": "answer_final",
            "data": {
                "text": "Only the first source. [1]",
                "citations": [{"citation_id": 1}],
                "used_citation_ids": [1],
            },
        },
    )

    message = session["messages"][message_index]
    assert message["content"] == "Only the first source. [1]"
    assert message["citations"] == [{"citation_id": 1}]
    assert message["used_citation_ids"] == [1]


def test_answer_final_with_empty_citations_clears_preliminary_sources() -> None:
    session = {}
    state.ensure_state(session)
    message_index = state.start_assistant_message(session)

    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {
            "event": "sources",
            "data": {"citations": [{"citation_id": 1}, {"citation_id": 2}]},
        },
    )
    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {
            "event": "answer_final",
            "data": {
                "text": (
                    "I do not have enough information in the available knowledge "
                    "base to answer that reliably."
                ),
                "citations": [],
                "used_citation_ids": [],
            },
        },
    )

    message = session["messages"][message_index]
    assert message["citations"] == []
    assert message["used_citation_ids"] == []
    assert "not have enough information" in message["content"]


def test_done_event_can_replace_citations_again() -> None:
    session = {}
    state.ensure_state(session)
    message_index = state.start_assistant_message(session)

    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {
            "event": "sources",
            "data": {"citations": [{"citation_id": 1}, {"citation_id": 2}]},
        },
    )
    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {
            "event": "done",
            "data": {
                "ask_run_id": "ask-1",
                "citations": [{"citation_id": 1}],
                "used_citation_ids": [1],
            },
        },
    )

    message = session["messages"][message_index]
    assert message["ask_run_id"] == "ask-1"
    assert message["citations"] == [{"citation_id": 1}]
    assert message["used_citation_ids"] == [1]


def test_final_sources_event_replaces_preliminary_citations() -> None:
    session = {}
    state.ensure_state(session)
    message_index = state.start_assistant_message(session)

    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {
            "event": "sources",
            "data": {"citations": [{"citation_id": 1}, {"citation_id": 2}]},
        },
    )
    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {
            "event": "final_sources",
            "data": {"citations": [{"citation_id": 1}], "used_citation_ids": [1]},
        },
    )

    message = session["messages"][message_index]
    assert message["citations"] == [{"citation_id": 1}]
    assert message["used_citation_ids"] == [1]


def test_stream_error_clears_preliminary_sources_and_used_ids() -> None:
    session = {}
    state.ensure_state(session)
    message_index = state.start_assistant_message(session)
    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {
            "event": "sources",
            "data": {"citations": [{"citation_id": 1}], "used_citation_ids": [1]},
        },
    )
    session["messages"][message_index]["used_citation_ids"] = [1]

    state.apply_stream_event_to_assistant_message(
        session,
        message_index,
        {"event": "error", "data": {"message": "Generation failed"}},
    )

    message = session["messages"][message_index]
    assert message["status"] == "error"
    assert message["citations"] == []
    assert message["used_citation_ids"] == []
