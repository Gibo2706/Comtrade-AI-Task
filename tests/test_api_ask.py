from api_helpers import fake_answer_result, override_answer_generator
import pytest


@pytest.mark.anyio
async def test_ask_returns_mocked_answer_and_stores_run(api_client_context) -> None:
    client, repository, app = api_client_context
    override_answer_generator(
        app,
        lambda request: fake_answer_result(request.question),
    )

    response = await client.post(
        "/ask",
        json={"question": "What should I do if I clicked a phishing link?"},
    )
    body = response.json()
    stored = repository.get_ask_run(body["ask_run_id"])

    assert response.status_code == 200
    assert body["answer"] == "Report it to the service desk. [1]"
    assert body["guardrails"]["refused"] is False
    assert stored is not None
    assert stored.status == "success"


@pytest.mark.anyio
async def test_ask_refusal_response_is_stored_as_refused(api_client_context) -> None:
    client, repository, app = api_client_context
    override_answer_generator(
        app,
        lambda request: fake_answer_result(
            request.question,
            answer=(
                "I do not have enough information in the available knowledge "
                "base to answer that reliably."
            ),
            refused=True,
        ),
    )

    response = await client.post("/ask", json={"question": "What is the company car policy?"})
    body = response.json()
    stored = repository.get_ask_run(body["ask_run_id"])

    assert response.status_code == 200
    assert body["guardrails"]["refused"] is True
    assert stored is not None
    assert stored.status == "refused"
    assert stored.guardrail_refused is True


@pytest.mark.anyio
async def test_ask_debug_response_exposes_answerability_metadata(api_client_context) -> None:
    client, _, app = api_client_context
    override_answer_generator(
        app,
        lambda request: fake_answer_result(
            request.question,
            answer=(
                "I do not have enough information in the available knowledge "
                "base to answer that reliably."
            ),
            refused=True,
        ),
    )

    response = await client.post(
        "/ask",
        json={"question": "What is the company car policy?", "include_debug": True},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["guardrails"]["metadata"]["answerability_supported"] is False
    assert body["retrieval"]["answerability_supported"] is False
    assert body["retrieval"]["answerability_query_domain_terms"] == ["company car"]


@pytest.mark.anyio
async def test_ask_validation_rejects_blank_question(api_client_context) -> None:
    client, _, _ = api_client_context

    response = await client.post("/ask", json={"question": "   "})

    assert response.status_code == 400
