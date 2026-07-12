import pytest

from api_helpers import fake_stream_events, override_answer_generator, override_answer_stream_generator
from app.sse_client import parse_sse_lines
from src.api.routes.ask import _stream_answer_events
from src.api.schemas import AskRequest
from src.generation.streaming import AnswerStreamEvent


@pytest.mark.anyio
async def test_streaming_endpoint_returns_sse_events_and_stores_run(api_client_context) -> None:
    client, repository, app = api_client_context
    override_answer_stream_generator(app, lambda request: fake_stream_events(request.question))

    response = await client.post(
        "/ask/stream",
        json={"question": "What should I do if I clicked a phishing link?"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: status" in response.text
    assert "event: answer_delta" in response.text
    assert response.text.count("event: answer_delta") >= 3
    assert "event: answer_final" in response.text
    assert "event: done" in response.text
    assert repository.get_stats().ask_runs_total == 1
    assert repository.list_recent_ask_runs(1)[0].answer == "Report it now. [1]"


@pytest.mark.anyio
async def test_streaming_endpoint_answer_final_includes_pruned_citations(api_client_context) -> None:
    client, _, app = api_client_context

    preliminary_citations = [
        {"citation_id": 1, "doc_id": "doc-1", "title": "Used Source"},
        {"citation_id": 2, "doc_id": "doc-2", "title": "Unused Source"},
    ]
    final_result = {
        "question": "What should I do?",
        "answer": "Use the first source. [1]",
        "citations": [preliminary_citations[0]],
        "used_citation_ids": [1],
        "unused_context_citation_ids": [2],
        "retrieval": {"query_intent": {"query_type": "security_incident"}},
        "guardrails": {"refused": False, "reason": None, "warnings": []},
        "timing": {"total_ms": 10},
        "llm": {
            "provider": "fake",
            "model": "fake-model",
            "prompt_tokens": 1,
            "completion_tokens": 1,
            "total_tokens": 2,
        },
    }

    def stream_generator(request):
        yield AnswerStreamEvent("sources", {"citations": preliminary_citations})
        yield AnswerStreamEvent("answer_delta", {"text": "Use the first source. [1]"})
        yield AnswerStreamEvent(
            "answer_final",
            {"text": "Use the first source. [1]"},
            result=final_result,
        )

    override_answer_stream_generator(app, stream_generator)

    response = await client.post("/ask/stream", json={"question": "What should I do?"})
    events = list(parse_sse_lines(response.text.splitlines()))
    answer_final = next(event for event in events if event["event"] == "answer_final")
    done = next(event for event in events if event["event"] == "done")

    assert response.status_code == 200
    assert [citation["citation_id"] for citation in answer_final["data"]["citations"]] == [1]
    assert answer_final["data"]["used_citation_ids"] == [1]
    assert [citation["citation_id"] for citation in done["data"]["citations"]] == [1]


@pytest.mark.anyio
async def test_streaming_endpoint_does_not_call_non_streaming_generator(api_client_context) -> None:
    client, _, app = api_client_context

    def failing_non_streaming_generator(request):
        raise AssertionError("non-streaming generator should not be called")

    override_answer_generator(app, failing_non_streaming_generator)
    override_answer_stream_generator(app, lambda request: fake_stream_events(request.question))

    response = await client.post(
        "/ask/stream",
        json={"question": "What should I do if I clicked a phishing link?"},
    )

    assert response.status_code == 200
    assert "event: done" in response.text


@pytest.mark.anyio
async def test_streaming_endpoint_stores_refused_run(api_client_context) -> None:
    client, repository, app = api_client_context
    calls = {"count": 0}

    def refused_stream_generator(request):
        calls["count"] += 1
        return fake_stream_events(request.question, refused=True)

    override_answer_stream_generator(app, refused_stream_generator)

    response = await client.post("/ask/stream", json={"question": "What is the company car policy?"})
    record = repository.list_recent_ask_runs(1)[0]

    assert response.status_code == 200
    assert "event: answer_delta" in response.text
    assert "event: answer_final" in response.text
    assert "event: done" in response.text
    assert calls["count"] == 1
    assert record.status == "refused"


@pytest.mark.anyio
async def test_streaming_endpoint_refusal_final_events_have_empty_citations(
    api_client_context,
) -> None:
    client, _, app = api_client_context
    override_answer_stream_generator(
        app,
        lambda request: fake_stream_events(request.question, refused=True),
    )

    response = await client.post("/ask/stream", json={"question": "Can I bring my dog?"})
    events = list(parse_sse_lines(response.text.splitlines()))
    answer_final = next(event for event in events if event["event"] == "answer_final")
    done = next(event for event in events if event["event"] == "done")

    assert response.status_code == 200
    assert answer_final["data"]["citations"] == []
    assert answer_final["data"]["used_citation_ids"] == []
    assert done["data"]["citations"] == []
    assert done["data"]["used_citation_ids"] == []


@pytest.mark.anyio
async def test_streaming_endpoint_emits_error_event_on_generation_failure(api_client_context) -> None:
    client, repository, app = api_client_context

    def failing_stream_generator(request):
        raise RuntimeError("boom")

    override_answer_stream_generator(app, failing_stream_generator)

    response = await client.post("/ask/stream", json={"question": "What should I do?"})
    record = repository.list_recent_ask_runs(1)[0]

    assert response.status_code == 200
    assert "event: error" in response.text
    assert record.status == "error"


@pytest.mark.anyio
async def test_streaming_endpoint_stores_error_after_mid_stream_failure(api_client_context) -> None:
    client, repository, app = api_client_context

    def failing_mid_stream_generator(request):
        yield AnswerStreamEvent(
            "status",
            {"stage": "generation", "message": "Generating grounded answer"},
        )
        yield AnswerStreamEvent("answer_delta", {"text": "partial"})
        raise RuntimeError("stream broke")

    override_answer_stream_generator(app, failing_mid_stream_generator)

    response = await client.post("/ask/stream", json={"question": "What should I do?"})
    record = repository.list_recent_ask_runs(1)[0]

    assert response.status_code == 200
    assert "event: answer_delta" in response.text
    assert "event: error" in response.text
    assert record.status == "error"


@pytest.mark.anyio
async def test_cancelled_stream_does_not_persist_partial_answer(
    api_client_context,
) -> None:
    _, repository, _ = api_client_context
    request = AskRequest(question="What should I do?")

    def partial_stream(_request):
        yield AnswerStreamEvent(
            "status",
            {"stage": "generation", "message": "Generating grounded answer"},
        )
        yield AnswerStreamEvent("answer_delta", {"text": "partial"})
        raise AssertionError("cancelled stream must not be resumed")

    events = _stream_answer_events(
        request,
        request,
        None,
        repository,
        partial_stream,
    )

    await anext(events)  # request received
    await anext(events)  # generation status
    await anext(events)  # partial answer
    await events.aclose()

    assert repository.get_stats().ask_runs_total == 0
