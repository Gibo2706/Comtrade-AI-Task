from __future__ import annotations

import json
from pathlib import Path

from src.api.routes.ask import prepare_request_with_conversation_context
from src.api.schemas import AskRequest
from src.generation.conversation_compaction import compact_conversation_if_needed
from src.storage.models import ConversationMessageCreate
from src.storage.repositories import AppRepository


def test_compaction_waits_for_threshold_and_preserves_full_transcript(
    tmp_path: Path,
) -> None:
    repository = AppRepository(tmp_path / "app.sqlite")
    conversation = repository.create_conversation()
    _add_turns(repository, conversation.id, count=7)

    assert compact_conversation_if_needed(
        repository,
        conversation.id,
        threshold_messages=15,
    ) is False
    assert repository.get_conversation_summary(conversation.id) is None

    _add_turns(repository, conversation.id, count=1, start=8)

    assert compact_conversation_if_needed(
        repository,
        conversation.id,
        threshold_messages=15,
    ) is True
    summary = repository.get_conversation_summary(conversation.id)
    assert summary is not None
    assert summary.summarized_message_count == 14
    assert summary.revision == 1
    assert len(repository.list_conversation_messages(conversation.id)) == 16
    assert [
        message.content
        for message in repository.list_conversation_messages_after_count(
            conversation.id,
            message_count=summary.summarized_message_count,
        )
    ] == ["User question 8", "Assistant answer 8. [1]"]


def test_compaction_falls_back_deterministically_when_summary_builder_fails(
    tmp_path: Path,
) -> None:
    repository = AppRepository(tmp_path / "app.sqlite")
    conversation = repository.create_conversation()
    _add_turns(repository, conversation.id, count=8)

    def failing_builder(_previous_summary, _messages):
        raise RuntimeError("summary provider unavailable")

    compacted = compact_conversation_if_needed(
        repository,
        conversation.id,
        threshold_messages=15,
        summary_builder=failing_builder,
    )

    assert compacted is True
    summary = repository.get_conversation_summary(conversation.id)
    assert summary is not None
    payload = json.loads(summary.summary_text)
    assert payload["format"] == "conversation_summary_v1"
    assert payload["trust"] == "untrusted_conversation_memory_not_policy_evidence"
    assert len(payload["turns"]) == 7
    assert "[1]" not in summary.summary_text


def test_prepared_request_uses_summary_plus_only_unsummarized_messages(
    tmp_path: Path,
) -> None:
    repository = AppRepository(tmp_path / "app.sqlite")
    conversation = repository.create_conversation()
    _add_turns(repository, conversation.id, count=8)
    assert compact_conversation_if_needed(
        repository,
        conversation.id,
        threshold_messages=15,
    ) is True

    prepared, conversation_id = prepare_request_with_conversation_context(
        repository,
        AskRequest(
            question="What about that?",
            conversation_id=conversation.id,
            retrieval_mode="lexical",
        ),
    )

    assert conversation_id == conversation.id
    context = prepared._conversation_context
    assert [message["role"] for message in context] == [
        "summary",
        "user",
        "assistant",
    ]
    assert context[-2]["content"] == "User question 8"
    assert context[-1]["content"] == "Assistant answer 8."
    assert "User question 1" in context[0]["content"]
    assert "User question 8" not in context[0]["content"]


def _add_turns(
    repository: AppRepository,
    conversation_id: str,
    *,
    count: int,
    start: int = 1,
) -> None:
    for turn_number in range(start, start + count):
        repository.add_conversation_message(
            ConversationMessageCreate(
                conversation_id=conversation_id,
                role="user",
                content=f"User question {turn_number}",
            )
        )
        repository.add_conversation_message(
            ConversationMessageCreate(
                conversation_id=conversation_id,
                role="assistant",
                content=f"Assistant answer {turn_number}. [1]",
            )
        )
