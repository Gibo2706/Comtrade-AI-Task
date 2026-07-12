from api_helpers import fake_answer_result, override_answer_generator
import pytest


@pytest.mark.anyio
async def test_create_and_get_conversation_messages(api_client_context) -> None:
    client, repository, _ = api_client_context

    created = await client.post("/conversations", json={"title": "Support chat"})
    conversation_id = created.json()["id"]
    messages = await client.get(f"/conversations/{conversation_id}/messages")

    assert created.status_code == 200
    assert repository.get_conversation(conversation_id) is not None
    assert messages.status_code == 200
    assert messages.json()["messages"] == []


@pytest.mark.anyio
async def test_ask_stores_conversation_messages_when_conversation_id_provided(api_client_context) -> None:
    client, repository, app = api_client_context
    override_answer_generator(app, lambda request: fake_answer_result(request.question))
    created = await client.post("/conversations", json={"title": "Support chat"})
    conversation_id = created.json()["id"]

    response = await client.post(
        "/ask",
        json={
            "question": "What should I do if I clicked a phishing link?",
            "conversation_id": conversation_id,
        },
    )

    messages = repository.list_conversation_messages(conversation_id)
    assert response.status_code == 200
    assert response.json()["conversation_id"] == conversation_id
    assert [message.role for message in messages] == ["user", "assistant"]
    assert messages[0].ask_run_id == response.json()["ask_run_id"]
    assert messages[1].content == "Report it to the service desk. [1]"


@pytest.mark.anyio
async def test_ask_without_conversation_id_behaves_as_before(api_client_context) -> None:
    client, repository, app = api_client_context
    override_answer_generator(app, lambda request: fake_answer_result(request.question))

    response = await client.post("/ask", json={"question": "What should I do?"})

    assert response.status_code == 200
    assert response.json().get("conversation_id") is None
    assert repository.list_recent_ask_runs(limit=1)


@pytest.mark.anyio
async def test_ask_rejects_unknown_conversation_id(api_client_context) -> None:
    client, _, app = api_client_context
    override_answer_generator(app, lambda request: fake_answer_result(request.question))

    response = await client.post(
        "/ask",
        json={"question": "What should I do?", "conversation_id": "missing-conversation"},
    )

    assert response.status_code == 400
    assert "Unknown conversation_id" in response.json()["detail"]
