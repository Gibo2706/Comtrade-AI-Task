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
    assert repository.get_conversation(conversation_id).title == "Support chat"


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


@pytest.mark.anyio
async def test_list_conversations_returns_newest_first_wrapper_and_pagination(
    api_client_context,
) -> None:
    client, _, _ = api_client_context
    created_ids: list[str] = []
    for title in ("First", "Second", "Third"):
        response = await client.post("/conversations", json={"title": title})
        created_ids.append(response.json()["id"])

    response = await client.get("/conversations", params={"limit": 2, "offset": 1})

    assert response.status_code == 200
    assert set(response.json()) == {"conversations"}
    conversations = response.json()["conversations"]
    assert [conversation["id"] for conversation in conversations] == [
        created_ids[1],
        created_ids[0],
    ]
    assert all(conversation["message_count"] == 0 for conversation in conversations)
    assert all(conversation["preview"] is None for conversation in conversations)


@pytest.mark.anyio
async def test_completed_turn_schedules_background_summary_compaction(
    api_client_context,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, repository, app = api_client_context
    monkeypatch.setenv("CONVERSATION_COMPACTION_THRESHOLD_MESSAGES", "3")
    override_answer_generator(app, lambda request: fake_answer_result(request.question))
    created = await client.post("/conversations", json={})
    conversation_id = created.json()["id"]

    for question in ("What is the VPN policy?", "What about remote access?"):
        response = await client.post(
            "/ask",
            json={"question": question, "conversation_id": conversation_id},
        )
        assert response.status_code == 200

    summary = repository.get_conversation_summary(conversation_id)
    assert summary is not None
    assert summary.summarized_message_count == 2
    assert len(repository.list_conversation_messages(conversation_id)) == 4
