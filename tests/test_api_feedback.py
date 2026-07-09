import pytest

from src.storage.models import AskRunCreate


@pytest.mark.anyio
async def test_feedback_stores_valid_rating(api_client_context) -> None:
    client, repository, _ = api_client_context
    ask_run = repository.create_ask_run(
        AskRunCreate(question="Question?", answer="Answer.", status="success")
    )

    response = await client.post(
        "/feedback",
        json={
            "ask_run_id": ask_run.id,
            "rating": "up",
            "comment": "Good citation quality.",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "stored"
    assert repository.get_stats().feedback_total == 1


@pytest.mark.anyio
async def test_feedback_rejects_invalid_rating(api_client_context) -> None:
    client, _, _ = api_client_context

    response = await client.post("/feedback", json={"rating": "great"})

    assert response.status_code == 400
