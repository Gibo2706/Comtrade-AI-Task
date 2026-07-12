from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from app.sse_client import parse_sse_lines
from src.api.dependencies import (
    _answer_options_from_request,
    get_answer_generator,
    get_answer_stream_generator,
)
from src.api.routes.ask import (
    _stream_answer_events,
    prepare_request_with_conversation_context,
)
from src.api.schemas import AskRequest
from src.generation.answer_service import generate_answer_result
from src.generation.dialogue_state import DialogueState, SECURITY_FIELDS
from src.generation.streaming import AnswerStreamEvent
from src.llm.base import LLMResponse, LLMStreamDelta
from src.retrieval.models import SearchFilters, SearchResult
from src.storage.models import ConversationCreate


FIRST_MALWARE_QUESTION = "I've clicked on malware."
MALWARE_DETAILS = (
    'I saw "Your PC is infected", there was scan-and-remove.exe '
    "for removal of viruses and I think that was a virus."
)
SECURITY_DOC_ID = "int_internal_security_escalation_matrix"


@pytest.mark.anyio
async def test_exact_two_turn_malware_flow_uses_context_before_retrieval_and_guardrails(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = repository.create_conversation(
        ConversationCreate(title="Malware follow-up")
    ).id
    search = RecordingSecuritySearch()
    provider = ScriptedProvider(
        responses=[
            (
                "Stop interacting with the suspicious content and follow the internal "
                "security escalation procedure. [1]\n\n"
                "Tell me the alert, filename and time, and whether you entered "
                "credentials or approved MFA."
            ),
            (
                "Do not run scan-and-remove.exe or interact further with the popup. [1]\n\n"
                "Draft incident report\n\n"
                "Incident type: Suspected malware.\n"
                'Reported by user - alert: "Your PC is infected".\n'
                "Reported by user - filename: scan-and-remove.exe.\n\n"
                "Still needed: whether the file was opened or executed, whether "
                "credentials were entered, whether MFA was approved, when it occurred, "
                "and the device name or asset tag. Follow the internal escalation "
                "procedure immediately. [1]"
            ),
        ]
    )
    _override_actual_answer_service(app, search=search, provider=provider)

    first_response = await client.post(
        "/ask",
        json={
            "question": FIRST_MALWARE_QUESTION,
            "conversation_id": conversation_id,
            "retrieval_mode": "lexical",
            "include_debug": True,
            "top_k": 1,
            "candidate_k": 1,
            "max_chunks": 1,
        },
    )

    assert first_response.status_code == 200
    assert first_response.json()["guardrails"]["refused"] is False
    opened_state = repository.get_conversation_dialogue_state(conversation_id)
    assert opened_state is not None
    assert opened_state.state["active_task"] == "collect_security_incident_details"
    assert opened_state.state["revision"] == 1

    second_response = await client.post(
        "/ask",
        json={
            "question": MALWARE_DETAILS,
            "conversation_id": conversation_id,
            "retrieval_mode": "lexical",
            "include_debug": True,
            "top_k": 1,
            "candidate_k": 1,
            "max_chunks": 1,
        },
    )
    body = second_response.json()

    assert second_response.status_code == 200
    assert body["guardrails"]["refused"] is False
    assert provider.generate_calls == 2
    assert len(search.queries) == 2
    contextual_query = search.queries[1]
    assert contextual_query != MALWARE_DETAILS
    assert "suspected malware security incident" in contextual_query
    assert 'alert_text: "Your PC is infected"' in contextual_query
    assert 'suspicious_filename: "scan-and-remove.exe"' in contextual_query
    assert body["retrieval"]["raw_question"] == MALWARE_DETAILS
    assert body["retrieval"]["contextual_retrieval_query"] == contextual_query
    assert body["retrieval"]["follow_up_detected"] is True
    assert body["retrieval"]["follow_up_reason"] == "requested_fields_supplied"
    assert body["retrieval"]["inherited_intent"] == "security_incident"
    assert body["retrieval"]["active_task"] == "collect_security_incident_details"
    assert body["retrieval"]["state_expired"] is False
    assert body["retrieval"]["domain_switch_detected"] is False
    assert body["retrieval"]["dialogue_outcome"] == "grounded_answer"
    assert body["retrieval"]["collected_fields"]["alert_text"] == "Your PC is infected"
    assert (
        body["retrieval"]["collected_fields"]["suspicious_filename"]
        == "scan-and-remove.exe"
    )
    assert [citation["doc_id"] for citation in body["citations"]] == [SECURITY_DOC_ID]
    assert body["retrieval"]["used_citation_ids"] == [1]
    assert "Server-controlled workflow context:" in provider.messages[1][-1]["content"]
    assert "Reported by user" in body["answer"]

    messages = repository.list_conversation_messages(conversation_id)
    assert [message.role for message in messages] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert messages[2].content == MALWARE_DETAILS
    assert messages[2].citations == []
    assert messages[3].citations[0]["doc_id"] == SECURITY_DOC_ID
    assert {message.ask_run_id for message in messages[2:]} == {
        body["ask_run_id"]
    }
    assert repository.get_stats().ask_runs_total == 2


@pytest.mark.anyio
async def test_dialogue_clarification_is_deterministic_and_skips_llm(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = _conversation_with_security_state(repository)
    search = RecordingSecuritySearch()
    provider = ScriptedProvider(responses=[])
    _override_actual_answer_service(app, search=search, provider=provider)

    response = await client.post(
        "/ask",
        json={
            "question": "I'm not sure.",
            "conversation_id": conversation_id,
            "retrieval_mode": "lexical",
            "include_debug": True,
            "top_k": 1,
            "candidate_k": 1,
            "max_chunks": 1,
        },
    )
    body = response.json()

    assert response.status_code == 200
    assert provider.generate_calls == 0
    assert len(search.queries) == 1
    assert body["answer"] == "Did you only see the file, or did you download, open, or run it?"
    assert body["guardrails"]["refused"] is False
    assert body["guardrails"]["reason"] == "dialogue_clarification_required"
    assert body["retrieval"]["dialogue_outcome"] == "clarification_required"
    assert body["retrieval"]["follow_up_detected"] is True
    assert body["citations"] == []
    assert body["llm"].get("model") is None
    state = repository.get_conversation_dialogue_state(conversation_id)
    assert state is not None
    assert state.revision == 2
    assert state.state["remaining_turns"] == 1
    assert repository.get_stats().ask_runs_total == 1
    assert len(repository.list_conversation_messages(conversation_id)) == 2


@pytest.mark.anyio
async def test_explicit_company_car_switch_refuses_without_llm_and_clears_state(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = _conversation_with_security_state(repository)
    search = RecordingSecuritySearch()
    provider = ScriptedProvider(responses=[])
    _override_actual_answer_service(app, search=search, provider=provider)

    response = await client.post(
        "/ask",
        json={
            "question": "What is the company car policy?",
            "conversation_id": conversation_id,
            "retrieval_mode": "lexical",
            "include_debug": True,
            "top_k": 1,
            "candidate_k": 1,
            "max_chunks": 1,
        },
    )
    body = response.json()

    assert response.status_code == 200
    assert provider.generate_calls == 0
    assert len(search.queries) == 1
    assert search.queries[0] == "What is the company car policy?"
    assert body["guardrails"]["refused"] is True
    assert body["guardrails"]["reason"] == "unsupported_business_domain"
    assert body["retrieval"]["domain_switch_detected"] is True
    assert body["retrieval"]["follow_up_detected"] is False
    assert body["retrieval"]["dialogue_outcome"] == "unsupported_refusal"
    assert body["citations"] == []
    assert body["retrieval"]["used_citation_ids"] == []
    assert body["llm"].get("model") is None
    assert repository.get_conversation_dialogue_state(conversation_id) is None
    assert repository.get_stats().ask_runs_total == 1
    assert len(repository.list_conversation_messages(conversation_id)) == 2


@pytest.mark.anyio
async def test_failed_stream_preserves_state_and_messages_and_clears_sources_once(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = _conversation_with_security_state(repository)
    state_before = repository.get_conversation_dialogue_state(conversation_id)
    messages_before = repository.list_conversation_messages(conversation_id)

    def failing_stream(request: AskRequest) -> Iterator[AnswerStreamEvent]:
        assert request._dialogue_context["active_task"] == (
            "collect_security_incident_details"
        )
        yield AnswerStreamEvent(
            "sources",
            {"citations": [{"citation_id": 1, "doc_id": SECURITY_DOC_ID}]},
        )
        yield AnswerStreamEvent("answer_delta", {"text": "partial unsafe answer"})
        raise RuntimeError("stream failed")

    _override_stream_generator(app, failing_stream)

    response = await client.post(
        "/ask/stream",
        json={
            "question": "The filename was scan-and-remove.exe.",
            "conversation_id": conversation_id,
            "include_debug": True,
        },
    )
    events = list(parse_sse_lines(response.text.splitlines()))

    assert response.status_code == 200
    assert [event["event"] for event in events].count("error") == 1
    assert events[-2] == {"event": "sources", "data": {"citations": []}}
    assert events[-1]["event"] == "error"
    assert events[-1]["data"]["citations"] == []
    assert events[-1]["data"]["used_citation_ids"] == []
    assert not any(event["event"] in {"answer_final", "done"} for event in events)
    assert repository.list_conversation_messages(conversation_id) == messages_before
    assert repository.get_conversation_dialogue_state(conversation_id) == state_before
    assert repository.get_stats().ask_runs_total == 1
    error_run = repository.list_recent_ask_runs(limit=2)
    assert len(error_run) == 1
    assert error_run[0].status == "error"


@pytest.mark.anyio
async def test_cancelled_stream_does_not_persist_or_advance_dialogue_state(
    api_client_context,
) -> None:
    _, repository, _ = api_client_context
    conversation_id = _conversation_with_security_state(repository)
    state_before = repository.get_conversation_dialogue_state(conversation_id)
    messages_before = repository.list_conversation_messages(conversation_id)
    request = AskRequest(
        question="The filename was scan-and-remove.exe.",
        conversation_id=conversation_id,
        include_debug=True,
    )
    generation_request, prepared_conversation_id = prepare_request_with_conversation_context(
        repository,
        request,
    )

    def partial_stream(_request: AskRequest) -> Iterator[AnswerStreamEvent]:
        yield AnswerStreamEvent(
            "sources",
            {"citations": [{"citation_id": 1, "doc_id": SECURITY_DOC_ID}]},
        )
        yield AnswerStreamEvent("answer_delta", {"text": "partial"})
        raise AssertionError("cancelled stream must not be resumed")

    events = _stream_answer_events(
        request,
        generation_request,
        prepared_conversation_id,
        repository,
        partial_stream,
    )

    await anext(events)  # received
    await anext(events)  # preliminary sources
    await anext(events)  # partial answer
    await events.aclose()

    assert repository.list_conversation_messages(conversation_id) == messages_before
    assert repository.get_conversation_dialogue_state(conversation_id) == state_before
    assert repository.get_stats().ask_runs_total == 0


class RecordingSecuritySearch:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def __call__(
        self,
        query: str,
        top_k: int,
        filters: SearchFilters,
        candidate_k: int,
        use_post_ranking: bool,
    ) -> list[SearchResult]:
        self.queries.append(query)
        assert top_k == 1
        assert candidate_k == 1
        assert filters == SearchFilters()
        assert use_post_ranking is True
        return [_security_result()]


class ScriptedProvider:
    provider_name = "fake"
    model_name = "fake-model"

    def __init__(self, responses: list[str]) -> None:
        self.responses = list(responses)
        self.generate_calls = 0
        self.messages: list[list[dict[str, str]]] = []

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        self.generate_calls += 1
        self.messages.append(messages)
        if not self.responses:
            raise AssertionError("LLM must not be called for this deterministic outcome")
        return LLMResponse(
            content=self.responses.pop(0),
            model=self.model_name,
            prompt_tokens=20,
            completion_tokens=30,
            total_tokens=50,
        )

    def stream_complete(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> Iterator[LLMStreamDelta]:
        raise AssertionError("This test provider is non-streaming")


def _override_actual_answer_service(
    app: Any,
    *,
    search: RecordingSecuritySearch,
    provider: ScriptedProvider,
) -> None:
    def generator(request: AskRequest) -> dict[str, Any]:
        options = _answer_options_from_request(request)
        return generate_answer_result(
            request.question,
            options=options,
            llm_provider=provider,
            search_fn=search,
        ).to_dict()

    async def dependency_override():
        return generator

    app.dependency_overrides[get_answer_generator] = dependency_override


def _override_stream_generator(app: Any, generator: Any) -> None:
    async def dependency_override():
        return generator

    app.dependency_overrides[get_answer_stream_generator] = dependency_override


def _conversation_with_security_state(repository: Any) -> str:
    conversation_id = repository.create_conversation(
        ConversationCreate(title="Active security workflow")
    ).id
    state = DialogueState(
        active_intent="security_incident",
        active_task="collect_security_incident_details",
        requested_fields=SECURITY_FIELDS,
        workflow_kind="suspected_malware",
        last_assistant_action="requested_security_incident_details",
        remaining_turns=2,
        state_created_at="2026-07-11T10:00:00Z",
        state_expires_at="2099-01-01T00:00:00Z",
        revision=1,
    )
    repository.set_conversation_dialogue_state(
        conversation_id,
        state.to_dict(),
        expected_revision=0,
    )
    return conversation_id


def _security_result() -> SearchResult:
    return SearchResult(
        rank=1,
        score=0.95,
        adjusted_score=0.97,
        candidate_rank=1,
        retrieval_source="lexical",
        retrieval_sources=("lexical",),
        lexical_score=0.95,
        payload={
            "chunk_id": f"{SECURITY_DOC_ID}__p001__chunk001",
            "doc_id": SECURITY_DOC_ID,
            "title": "Internal Security Escalation Matrix",
            "source": "internal/internal_security_escalation_matrix.pdf",
            "source_url": None,
            "section": "Malware and suspicious file escalation",
            "page_start": 1,
            "page_end": 2,
            "topic": "security_escalation",
            "subtopic": "malware_incident_reporting",
            "confidentiality": "Internal",
            "authority_rank": 1,
            "text": (
                "Employees who clicked suspicious content or encounter suspected malware "
                "must stop interacting with the file and immediately report the security "
                "incident. Collect the alert text, suspicious filename, occurrence time, "
                "device identifier, whether credentials were entered, whether MFA was "
                "approved, and whether customer data may be present. Security handles "
                "containment, escalation, and incident report preparation."
            ),
        },
    )
