from pathlib import Path

import pytest

from src.generation.dialogue_state import DialogueState, SECURITY_FIELDS
from src.storage.models import (
    AskRunCreate,
    ConversationCreate,
    ConversationMessageCreate,
    DialogueStateTransition,
)
from src.storage.repositories import AppRepository, DialogueStateConflictError


def test_conversation_storage_create_and_messages(tmp_path: Path) -> None:
    repository = AppRepository(tmp_path / "app.sqlite")

    conversation = repository.create_conversation(ConversationCreate(title="Support chat"))
    repository.add_conversation_message(
        ConversationMessageCreate(
            conversation_id=conversation.id,
            role="user",
            content="I lost my laptop.",
        )
    )
    repository.add_conversation_message(
        ConversationMessageCreate(
            conversation_id=conversation.id,
            role="assistant",
            content="Report it to Security. [1]",
            citations=[{"doc_id": "int_internal_security_escalation_matrix"}],
            timing={"total_ms": 20},
        )
    )

    messages = repository.list_conversation_messages(conversation.id)

    assert repository.get_conversation(conversation.id) is not None
    assert [message.role for message in messages] == ["user", "assistant"]
    assert messages[1].citations == [{"doc_id": "int_internal_security_escalation_matrix"}]
    assert messages[1].timing == {"total_ms": 20}


def test_conversation_message_order_is_stable_when_timestamps_match(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "src.storage.repositories._utc_now",
        lambda: "2026-07-10T10:00:00+00:00",
    )
    repository = AppRepository(tmp_path / "app.sqlite")
    conversation = repository.create_conversation(ConversationCreate(title="Ordered"))

    for content in ("first", "second", "third", "fourth"):
        repository.add_conversation_message(
            ConversationMessageCreate(
                conversation_id=conversation.id,
                role="user",
                content=content,
            )
        )

    all_messages = repository.list_conversation_messages(conversation.id)
    recent_messages = repository.list_recent_conversation_messages(
        conversation.id,
        limit=2,
    )

    assert [message.content for message in all_messages] == [
        "first",
        "second",
        "third",
        "fourth",
    ]
    assert [message.content for message in recent_messages] == ["third", "fourth"]


def test_dialogue_state_uses_cas_and_is_deleted_with_conversation(tmp_path: Path) -> None:
    repository = AppRepository(tmp_path / "app.sqlite")
    conversation = repository.create_conversation(ConversationCreate(title="Incident"))
    state = _security_dialogue_state(revision=1)

    created = repository.set_conversation_dialogue_state(
        conversation.id,
        state.to_dict(),
        expected_revision=0,
    )
    updated_payload = {**created.state, "revision": 2, "remaining_turns": 1}
    updated = repository.set_conversation_dialogue_state(
        conversation.id,
        updated_payload,
        expected_revision=1,
    )

    assert created.revision == 1
    assert updated.revision == 2
    with pytest.raises(DialogueStateConflictError):
        repository.set_conversation_dialogue_state(
            conversation.id,
            {**updated.state, "revision": 2},
            expected_revision=1,
        )

    assert repository.delete_conversation(conversation.id) is True
    assert repository.get_conversation_dialogue_state(conversation.id) is None


def test_finalization_rolls_back_run_and_messages_on_state_conflict(tmp_path: Path) -> None:
    repository = AppRepository(tmp_path / "app.sqlite")
    conversation = repository.create_conversation(ConversationCreate(title="Atomic"))
    original_state = repository.set_conversation_dialogue_state(
        conversation.id,
        _security_dialogue_state(revision=1).to_dict(),
        expected_revision=0,
    )
    ask_run = AskRunCreate(
        question="The filename was sample.exe.",
        answer="Draft updated. [1]",
        status="success",
        citations=[{"citation_id": 1, "doc_id": "security"}],
        used_citation_ids=[1],
    )
    conflicting_transition = DialogueStateTransition(
        action="upsert",
        state={**original_state.state, "revision": 3, "remaining_turns": 1},
        expected_revision=2,
    )

    with pytest.raises(DialogueStateConflictError):
        repository.finalize_conversation_turn(
            conversation_id=conversation.id,
            ask_run=ask_run,
            original_user_message=ask_run.question,
            final_assistant_message=str(ask_run.answer),
            state_transition=conflicting_transition,
        )

    assert repository.list_recent_ask_runs(limit=10) == []
    assert repository.list_conversation_messages(conversation.id) == []
    assert repository.get_conversation_dialogue_state(conversation.id) == original_state


def _security_dialogue_state(*, revision: int) -> DialogueState:
    return DialogueState(
        active_intent="security_incident",
        active_task="collect_security_incident_details",
        requested_fields=SECURITY_FIELDS,
        workflow_kind="suspected_malware",
        last_assistant_action="requested_security_incident_details",
        remaining_turns=2,
        state_created_at="2026-07-11T10:00:00Z",
        state_expires_at="2099-01-01T00:00:00Z",
        revision=revision,
    )
