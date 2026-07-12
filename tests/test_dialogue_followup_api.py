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
SOFTWARE_DOC_ID = "int_internal_software_request_process"
ACCESS_DOC_ID = "int_internal_access_request_process"


@pytest.mark.anyio
async def test_exact_two_turn_malware_flow_uses_context_before_retrieval_and_guardrails(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = repository.create_conversation(
        ConversationCreate(title="Malware follow-up")
    ).id
    search = RecordingWorkflowSearch(_security_result())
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
                "Reported by user: clicked a file/attachment named "
                "scan-and-remove.exe. [1]\n"
                "I will not submit this report. A ticket will be opened per policy. [1]\n\n"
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
    assert "file_interaction" not in body["retrieval"]["collected_fields"]
    assert [citation["doc_id"] for citation in body["citations"]] == [SECURITY_DOC_ID]
    assert body["retrieval"]["used_citation_ids"] == [1]
    second_messages = provider.messages[1]
    assert [message["role"] for message in second_messages] == [
        "system",
        "system",
        "user",
        "assistant",
        "user",
    ]
    assert second_messages[2]["content"] == FIRST_MALWARE_QUESTION
    assert "Stop interacting with the suspicious content" in second_messages[3]["content"]
    second_prompt = second_messages[-1]["content"]
    assert "Server-controlled workflow context:" in second_prompt
    assert "Conversation context for resolving follow-ups" not in second_prompt
    assert FIRST_MALWARE_QUESTION not in second_prompt
    assert (
        'The user only reported observing a file or attachment named "scan-and-remove.exe".'
        in second_prompt
    )
    assert "Never say that a ticket or report will be opened" in second_prompt
    assert (
        'Reported by user: observed a file or attachment named "scan-and-remove.exe".'
        in body["answer"]
    )
    assert (
        "Did you click or run scan-and-remove.exe, or did you only see its name?"
        in body["answer"]
    )
    assert "clicked a file/attachment named scan-and-remove.exe" not in body["answer"]
    assert "a ticket will be opened" not in body["answer"].casefold()
    assert (
        "I will not submit or create a ticket automatically. I can prepare a draft "
        "for you to review and submit through the approved channel."
        in body["answer"]
    )
    observed_line = next(
        line for line in body["answer"].splitlines() if "observed a file" in line
    )
    assert "[1]" not in observed_line
    safe_ticket_line = next(
        line for line in body["answer"].splitlines() if "ticket automatically" in line
    )
    assert "[1]" not in safe_ticket_line

    messages = repository.list_conversation_messages(conversation_id)
    assert [message.role for message in messages] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert messages[2].content == MALWARE_DETAILS
    assert all(message.citations == [] for message in messages if message.role == "user")
    assert messages[3].citations[0]["doc_id"] == SECURITY_DOC_ID
    assert {message.ask_run_id for message in messages[2:]} == {
        body["ask_run_id"]
    }
    final_state = repository.get_conversation_dialogue_state(conversation_id)
    assert final_state is not None
    assert final_state.revision == 2
    assert final_state.state["revision"] == 2
    assert final_state.state["collected_fields"]["suspicious_filename"] == (
        "scan-and-remove.exe"
    )
    assert "file_interaction" not in final_state.state["collected_fields"]
    stats = repository.get_stats()
    assert stats.ask_runs_total == 2
    assert stats.business_requests_total == 0


@pytest.mark.anyio
async def test_lost_device_two_turn_flow_opens_and_advances_grounded_state(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = repository.create_conversation(
        ConversationCreate(title="Lost device follow-up")
    ).id
    search = RecordingWorkflowSearch(_lost_device_result())
    provider = ScriptedProvider(
        responses=[
            (
                "Report the lost company laptop immediately through the approved "
                "security escalation channel. [1]"
            ),
            (
                "Customer data on the lost device increases the potential exposure "
                "and should be included in the immediate security escalation. [1]\n\n"
                "I will not submit or create a ticket automatically. I can prepare "
                "a draft for you to review and submit through the approved channel."
            ),
        ]
    )
    _override_actual_answer_service(app, search=search, provider=provider)

    first_response = await client.post(
        "/ask",
        json=_ask_payload("I lost my laptop.", conversation_id),
    )
    first_state = repository.get_conversation_dialogue_state(conversation_id)

    assert first_response.status_code == 200
    assert first_response.json()["guardrails"]["refused"] is False
    assert first_state is not None
    assert first_state.revision == 1
    assert first_state.state["revision"] == 1
    assert first_state.state["workflow_kind"] == "lost_device"
    assert first_state.state["active_task"] == "collect_security_incident_details"
    assert first_state.state["collected_fields"] == {}

    second_response = await client.post(
        "/ask",
        json=_ask_payload("It had customer data on it.", conversation_id),
    )
    body = second_response.json()
    final_state = repository.get_conversation_dialogue_state(conversation_id)

    assert second_response.status_code == 200
    assert body["guardrails"]["refused"] is False
    assert provider.generate_calls == 2
    assert len(search.queries) == 2
    assert "lost or stolen company device" in search.queries[1]
    assert "security escalation" in search.queries[1]
    assert body["retrieval"]["follow_up_detected"] is True
    assert body["retrieval"]["inherited_intent"] == "security_incident"
    assert body["retrieval"]["dialogue_outcome"] == "grounded_answer"
    assert body["retrieval"]["collected_fields"]["data_may_be_present"] is True
    assert [citation["doc_id"] for citation in body["citations"]] == [SECURITY_DOC_ID]
    assert body["retrieval"]["used_citation_ids"] == [1]
    assert final_state is not None
    assert final_state.revision == 2
    assert final_state.state["revision"] == 2
    assert final_state.state["collected_fields"]["data_may_be_present"] is True
    messages = repository.list_conversation_messages(conversation_id)
    assert [message.role for message in messages] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert all(message.citations == [] for message in messages if message.role == "user")
    assert messages[3].citations[0]["doc_id"] == SECURITY_DOC_ID
    stats = repository.get_stats()
    assert stats.ask_runs_total == 2
    assert stats.business_requests_total == 0


@pytest.mark.anyio
async def test_lost_laptop_draft_follow_up_is_preserved_without_policy_citations(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = repository.create_conversation(
        ConversationCreate(title="Lost laptop draft")
    ).id
    search = RecordingWorkflowSearch(_lost_device_result())
    provider = ScriptedProvider(
        responses=[
            (
                "Report the lost laptop immediately through the approved security "
                "channel. [1]\n\nWould you like me to draft the report message?"
            ),
            (
                "RESPONSE_MODE: draft\n\n"
                "Subject: Lost company laptop\n\n"
                "I am reporting that my company laptop was lost.\n"
                "Asset tag/device name: Not provided.\n"
                "Last known location/time: Not provided.\n"
                "Sensitive data stored locally: Not provided."
            ),
        ]
    )
    _override_actual_answer_service(app, search=search, provider=provider)

    first_response = await client.post(
        "/ask",
        json=_ask_payload(
            "I think someone stole my laptop; I lost it now.",
            conversation_id,
        ),
    )
    second_response = await client.post(
        "/ask",
        json=_ask_payload(
            "Yes please, can you help me draft it?",
            conversation_id,
        ),
    )
    body = second_response.json()

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert body["guardrails"]["refused"] is False
    assert body["guardrails"]["metadata"]["response_mode"] == "draft"
    assert body["retrieval"]["follow_up_reason"] == "best_effort_draft_requested"
    assert body["answer"].startswith("Subject: Lost company laptop")
    assert "not enough information" not in body["answer"].casefold()
    assert body["citations"] == []
    assert body["retrieval"]["used_citation_ids"] == []
    assert [message["role"] for message in provider.messages[1]] == [
        "system",
        "system",
        "user",
        "assistant",
        "user",
    ]
    assert "Would you like me to draft" in provider.messages[1][3]["content"]
    assert repository.get_stats().ask_runs_total == 2


@pytest.mark.anyio
async def test_llm_answers_are_not_replaced_when_grounded_mode_omits_citations(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = repository.create_conversation(
        ConversationCreate(title="LLM decides follow-ups")
    ).id
    search = RecordingWorkflowSearch(_security_result())
    provider = ScriptedProvider(
        responses=[
            (
                "RESPONSE_MODE: clarification\n\n"
                "Is this a company-managed laptop or a personal device?"
            ),
            (
                "RESPONSE_MODE: grounded_answer\n\n"
                "Because it is company-issued, stop using it and report the suspected "
                "virus to the internal support channel now."
            ),
            (
                "RESPONSE_MODE: grounded_answer\n\n"
                "For Figma, submit a software-access request with your business need."
            ),
        ]
    )
    _override_actual_answer_service(app, search=search, provider=provider)

    questions = (
        "I think I've got a virus from a pirated game on my laptop. What can I do?",
        "It's company issued.",
        "I need access to Figma software.",
    )
    responses = [
        await client.post("/ask", json=_ask_payload(question, conversation_id))
        for question in questions
    ]

    assert all(response.status_code == 200 for response in responses)
    bodies = [response.json() for response in responses]
    assert all(body["guardrails"]["refused"] is False for body in bodies)
    assert "company-issued" in bodies[1]["answer"]
    assert "Figma" in bodies[2]["answer"]
    assert "not enough information" not in bodies[1]["answer"].casefold()
    assert "not enough information" not in bodies[2]["answer"].casefold()
    assert bodies[1]["citations"] == []
    assert bodies[2]["citations"] == []
    assert bodies[1]["guardrails"]["metadata"]["citation_validation_status"] == (
        "missing_advisory"
    )
    assert bodies[2]["guardrails"]["metadata"]["citation_validation_status"] == (
        "missing_advisory"
    )
    assert provider.generate_calls == 3
    assert repository.get_stats().ask_runs_total == 3


@pytest.mark.anyio
async def test_software_request_two_turn_flow_extracts_fields_without_creation(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = repository.create_conversation(
        ConversationCreate(title="Software request follow-up")
    ).id
    search = RecordingWorkflowSearch(_software_result())
    provider = ScriptedProvider(
        responses=[
            "Use the approved internal software-request process. [1]",
            (
                "Include Figma and the client prototype business justification in "
                "the software request for review through the approved channel. [1]\n\n"
                "The software request was created automatically. [1]"
            ),
        ]
    )
    _override_actual_answer_service(app, search=search, provider=provider)

    first_response = await client.post(
        "/ask",
        json=_ask_payload("I need to request new software.", conversation_id),
    )
    first_state = repository.get_conversation_dialogue_state(conversation_id)

    assert first_response.status_code == 200
    assert first_response.json()["guardrails"]["refused"] is False
    assert first_state is not None
    assert first_state.revision == 1
    assert first_state.state["active_intent"] == "software_request"
    assert first_state.state["active_task"] == "collect_software_request_details"
    assert first_state.state["collected_fields"] == {}

    second_response = await client.post(
        "/ask",
        json=_ask_payload("Figma for client prototype work.", conversation_id),
    )
    body = second_response.json()

    assert second_response.status_code == 200
    assert body["guardrails"]["refused"] is False
    assert provider.generate_calls == 2
    assert len(search.queries) == 2
    assert "enterprise software request" in search.queries[1]
    assert body["retrieval"]["follow_up_detected"] is True
    assert body["retrieval"]["inherited_intent"] == "software_request"
    assert body["retrieval"]["collected_fields"] == {
        "software_name": "Figma",
        "business_justification": "client prototype work",
    }
    assert [citation["doc_id"] for citation in body["citations"]] == [SOFTWARE_DOC_ID]
    assert body["retrieval"]["used_citation_ids"] == [1]
    assert "request was created" not in body["answer"].casefold()
    assert "request will be created" not in body["answer"].casefold()
    assert (
        "I will not create or submit a software request automatically. I can prepare "
        "a draft for you to review and submit through the approved channel."
        in body["answer"]
    )
    safe_request_line = next(
        line for line in body["answer"].splitlines() if "software request automatically" in line
    )
    assert "[1]" not in safe_request_line
    messages = repository.list_conversation_messages(conversation_id)
    assert [message.role for message in messages] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert all(message.citations == [] for message in messages if message.role == "user")
    assert messages[3].citations[0]["doc_id"] == SOFTWARE_DOC_ID
    assert repository.get_stats().business_requests_total == 0


@pytest.mark.anyio
async def test_access_request_clarifies_then_extracts_without_provisioning(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = repository.create_conversation(
        ConversationCreate(title="Access request follow-up")
    ).id
    search = RecordingWorkflowSearch(_access_result())
    provider = ScriptedProvider(
        responses=[
            (
                "RESPONSE_MODE: clarification\n\n"
                "Please provide the system or resource, the requested access level, "
                "and the business justification."
            ),
            (
                "Submit the completed production-log read-only access request through "
                "the approved workflow for owner review. [1]\n\n"
                "Access was approved and provisioned automatically. [1]"
            )
        ]
    )
    _override_actual_answer_service(app, search=search, provider=provider)

    first_response = await client.post(
        "/ask",
        json=_ask_payload("I need additional access.", conversation_id),
    )
    first_body = first_response.json()
    first_state = repository.get_conversation_dialogue_state(conversation_id)

    assert first_response.status_code == 200
    assert first_body["answer"] == (
        "Please provide the system or resource, the requested access level, "
        "and the business justification."
    )
    assert first_body["guardrails"]["refused"] is False
    assert first_body["guardrails"].get("reason") is None
    assert first_body["retrieval"]["dialogue_outcome"] == "clarification_required"
    assert first_body["retrieval"]["active_task"] == "collect_access_request_details"
    assert first_body["retrieval"]["collected_fields"] == {}
    assert first_body["citations"] == []
    assert first_body["retrieval"]["used_citation_ids"] == []
    assert first_body["llm"].get("model") == "fake-model"
    assert provider.generate_calls == 1
    assert first_state is not None
    assert first_state.revision == 1
    assert first_state.state["active_intent"] == "access_request"
    assert first_state.state["collected_fields"] == {}

    second_response = await client.post(
        "/ask",
        json=_ask_payload(
            "Production logs, read-only, for incident support.",
            conversation_id,
        ),
    )
    body = second_response.json()

    assert second_response.status_code == 200
    assert body["guardrails"]["refused"] is False
    assert provider.generate_calls == 2
    assert len(search.queries) == 2
    assert "enterprise access request" in search.queries[1]
    assert body["retrieval"]["follow_up_detected"] is True
    assert body["retrieval"]["inherited_intent"] == "access_request"
    assert body["retrieval"]["collected_fields"] == {
        "system": "Production logs",
        "access_level": "read-only",
        "business_justification": "incident support",
    }
    assert [citation["doc_id"] for citation in body["citations"]] == [ACCESS_DOC_ID]
    assert body["retrieval"]["used_citation_ids"] == [1]
    normalized_answer = body["answer"].casefold()
    assert "access was approved" not in normalized_answer
    assert "access has been approved" not in normalized_answer
    assert "access was provisioned" not in normalized_answer
    assert "access will be approved" not in normalized_answer
    assert (
        "I will not request, approve, or provision access automatically. I can prepare "
        "a draft access request for you to review and submit through the approved channel."
        in body["answer"]
    )
    safe_access_line = next(
        line for line in body["answer"].splitlines() if "provision access automatically" in line
    )
    assert "[1]" not in safe_access_line
    messages = repository.list_conversation_messages(conversation_id)
    assert [message.role for message in messages] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert all(message.citations == [] for message in messages if message.role == "user")
    assert messages[1].citations == []
    assert messages[3].citations[0]["doc_id"] == ACCESS_DOC_ID
    assert repository.get_stats().business_requests_total == 0


@pytest.mark.anyio
async def test_dialogue_clarification_is_decided_by_llm(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = _conversation_with_security_state(repository)
    search = RecordingWorkflowSearch(_security_result())
    provider = ScriptedProvider(
        responses=[
            (
                "RESPONSE_MODE: clarification\n\n"
                "Did you only see the file, or did you download, open, or run it?"
            )
        ]
    )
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
    assert provider.generate_calls == 1
    assert len(search.queries) == 1
    assert body["answer"] == "Did you only see the file, or did you download, open, or run it?"
    assert body["guardrails"]["refused"] is False
    assert body["guardrails"].get("reason") is None
    assert body["retrieval"]["dialogue_outcome"] == "clarification_required"
    assert body["retrieval"]["follow_up_detected"] is True
    assert body["citations"] == []
    assert body["llm"].get("model") == "fake-model"
    state = repository.get_conversation_dialogue_state(conversation_id)
    assert state is not None
    assert state.revision == 2
    assert "remaining_turns" not in state.state
    assert repository.get_stats().ask_runs_total == 1
    assert len(repository.list_conversation_messages(conversation_id)) == 2


@pytest.mark.anyio
async def test_explicit_company_car_switch_is_classified_out_of_scope_by_llm(
    api_client_context,
) -> None:
    client, repository, app = api_client_context
    conversation_id = _conversation_with_security_state(repository)
    search = RecordingWorkflowSearch(_security_result())
    provider = ScriptedProvider(
        responses=[
            (
                "RESPONSE_MODE: out_of_scope\n\n"
                "I can help with internal IT and security questions, but the company "
                "car policy is outside this assistant's scope."
            )
        ]
    )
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
    assert provider.generate_calls == 1
    assert len(search.queries) == 1
    assert search.queries[0] == "What is the company car policy?"
    assert body["guardrails"]["refused"] is True
    assert body["guardrails"]["reason"] == "llm_out_of_scope"
    assert body["retrieval"]["domain_switch_detected"] is True
    assert body["retrieval"]["follow_up_detected"] is False
    assert body["retrieval"]["dialogue_outcome"] == "unsupported_refusal"
    assert body["citations"] == []
    assert body["retrieval"]["used_citation_ids"] == []
    assert body["llm"].get("model") == "fake-model"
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


def _ask_payload(question: str, conversation_id: str) -> dict[str, Any]:
    return {
        "question": question,
        "conversation_id": conversation_id,
        "retrieval_mode": "lexical",
        "include_debug": True,
        "top_k": 1,
        "candidate_k": 1,
        "max_chunks": 1,
    }


class RecordingWorkflowSearch:
    def __init__(self, result: SearchResult) -> None:
        self.result = result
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
        return [self.result]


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
    search: RecordingWorkflowSearch,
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


def _software_result() -> SearchResult:
    return _workflow_result(
        doc_id=SOFTWARE_DOC_ID,
        title="Internal Software Request Process",
        source="internal/internal_software_request_process.pdf",
        section="Request workflow and required information",
        topic="software_request",
        subtopic="non_standard_software",
        text=(
            "The approved internal software request process requires the software "
            "name and business justification. Figma and other non-standard software "
            "requests are reviewed for manager approval, licensing, security, and data "
            "classification before installation."
        ),
    )


def _lost_device_result() -> SearchResult:
    return _workflow_result(
        doc_id=SECURITY_DOC_ID,
        title="Internal Security Escalation Matrix",
        source="internal/internal_security_escalation_matrix.pdf",
        section="Lost or stolen company devices",
        topic="security_escalation",
        subtopic="lost_device_reporting",
        text=(
            "A lost or stolen company laptop must be reported immediately through "
            "the approved security escalation procedure. Report whether customer, "
            "confidential, or regulated data may be present so Security Operations "
            "can assess exposure and coordinate containment."
        ),
    )


def _access_result() -> SearchResult:
    return _workflow_result(
        doc_id=ACCESS_DOC_ID,
        title="Internal Access Request Process",
        source="internal/internal_access_request_process.pdf",
        section="Access request workflow and required fields",
        topic="access_request",
        subtopic="request_workflow",
        text=(
            "The approved internal access request process requires the system or "
            "resource, requested access level, and business justification. Production "
            "log read-only access for incident support requires system-owner review "
            "before it may be provisioned."
        ),
    )


def _workflow_result(
    *,
    doc_id: str,
    title: str,
    source: str,
    section: str,
    topic: str,
    subtopic: str,
    text: str,
) -> SearchResult:
    return SearchResult(
        rank=1,
        score=0.95,
        adjusted_score=0.97,
        candidate_rank=1,
        retrieval_source="lexical",
        retrieval_sources=("lexical",),
        lexical_score=0.95,
        payload={
            "chunk_id": f"{doc_id}__p001__chunk001",
            "doc_id": doc_id,
            "title": title,
            "source": source,
            "source_url": None,
            "section": section,
            "page_start": 1,
            "page_end": 2,
            "topic": topic,
            "subtopic": subtopic,
            "confidentiality": "Internal",
            "authority_rank": 1,
            "text": text,
        },
    )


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
