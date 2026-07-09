from pathlib import Path

from src.storage.models import ConversationCreate, ConversationMessageCreate
from src.storage.repositories import AppRepository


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
