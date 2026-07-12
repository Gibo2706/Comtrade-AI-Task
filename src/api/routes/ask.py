from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse

from src.api.dependencies import (
    AnswerGenerator,
    AnswerStreamGenerator,
    get_answer_generator,
    get_answer_stream_generator,
    get_api_settings,
    get_repository,
)
from src.api.schemas import AskRequest, AskResponse
from src.config import get_env_bool
from src.generation.conversation_memory import (
    build_conversation_context,
    expand_follow_up_query,
)
from src.generation.conversation_compaction import compact_conversation_in_background
from src.generation.dialogue_state import (
    DialogueResolution,
    DialogueState,
    next_dialogue_state,
    resolve_dialogue_turn,
)
from src.storage.models import (
    AskRunCreate,
    AskRunRecord,
    DialogueStateTransition,
)
from src.storage.repositories import AppRepository


router = APIRouter()
_STREAM_END = object()


@router.post("/ask", response_model=AskResponse, response_model_exclude_none=True)
async def ask(
    request: AskRequest,
    background_tasks: BackgroundTasks,
    repository: AppRepository = Depends(get_repository),
    answer_generator: AnswerGenerator = Depends(get_answer_generator),
) -> AskResponse:
    try:
        generation_request, conversation_id = prepare_request_with_conversation_context(
            repository, request
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        result = answer_generator(generation_request)
        record = store_completed_answer(
            repository,
            generation_request,
            conversation_id,
            request.question,
            result,
        )
        _schedule_conversation_compaction(
            background_tasks,
            repository,
            conversation_id,
        )
    except Exception as exc:
        _store_error_result_safely(repository, request.question, exc)
        raise HTTPException(status_code=500, detail="Answer generation failed.") from exc

    return build_ask_response(
        record.id,
        result,
        include_debug=request.include_debug,
        conversation_id=conversation_id,
    )


@router.post("/ask/stream")
async def ask_stream(
    request: AskRequest,
    background_tasks: BackgroundTasks,
    repository: AppRepository = Depends(get_repository),
    answer_stream_generator: AnswerStreamGenerator = Depends(get_answer_stream_generator),
) -> StreamingResponse:
    try:
        generation_request, conversation_id = prepare_request_with_conversation_context(
            repository, request
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return StreamingResponse(
        _stream_answer_events(
            request,
            generation_request,
            conversation_id,
            repository,
            answer_stream_generator,
            background_tasks,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
        background=background_tasks,
    )


def prepare_request_with_conversation_context(
    repository: AppRepository,
    request: AskRequest,
) -> tuple[AskRequest, str | None]:
    if (
        not request.conversation_id
        or not get_api_settings().store_conversations
        or not get_env_bool("CONVERSATION_MEMORY_ENABLED", True)
    ):
        return request, None

    conversation = repository.get_conversation(request.conversation_id)
    if conversation is None:
        raise ValueError("Unknown conversation_id; create a conversation before using it")
    summary = repository.get_conversation_summary(conversation.id)
    summarized_message_count = (
        summary.summarized_message_count if summary is not None else 0
    )
    unsummarized_messages = repository.list_conversation_messages_after_count(
        conversation.id,
        message_count=summarized_message_count,
    )
    conversation_context = build_conversation_context(
        unsummarized_messages,
        summary_text=summary.summary_text if summary is not None else None,
    )
    state_record = repository.get_conversation_dialogue_state(conversation.id)
    dialogue_state = (
        DialogueState.from_dict(state_record.state)
        if state_record is not None
        else None
    )
    dialogue_resolution = resolve_dialogue_turn(request.question, dialogue_state)
    retrieval_query = dialogue_resolution.contextual_retrieval_query
    if dialogue_state is None:
        retrieval_query = expand_follow_up_query(
            request.question,
            unsummarized_messages,
        )
    generation_request = request.model_copy()
    generation_request._conversation_context = list(conversation_context)
    generation_request._retrieval_query = retrieval_query
    generation_request._dialogue_context = dialogue_resolution.to_generation_context()
    generation_request._dialogue_state_before = (
        dialogue_state.to_dict() if dialogue_state is not None else None
    )
    generation_request._dialogue_resolution = dialogue_resolution
    return generation_request, conversation.id


def store_completed_answer(
    repository: AppRepository,
    generation_request: AskRequest,
    conversation_id: str | None,
    question: str,
    result: dict[str, Any],
) -> AskRunRecord:
    ask_run = _answer_run_create(question, result)
    if conversation_id is None:
        return repository.create_ask_run(ask_run)
    finalized = repository.finalize_conversation_turn(
        conversation_id=conversation_id,
        ask_run=ask_run,
        original_user_message=question,
        final_assistant_message=str(result.get("answer", "")),
        state_transition=_dialogue_state_transition(generation_request, result),
    )
    return finalized.ask_run


def _answer_run_create(question: str, result: dict[str, Any]) -> AskRunCreate:
    guardrails = result.get("guardrails", {})
    retrieval = result.get("retrieval", {})
    llm = result.get("llm", {})
    refused = bool(guardrails.get("refused", False))
    return AskRunCreate(
        question=question,
        answer=str(result.get("answer", "")),
        status="refused" if refused else "success",
        guardrail_refused=refused,
        guardrail_reason=guardrails.get("reason"),
        query_intent=retrieval.get("query_intent"),
        citations=list(result.get("citations", [])),
        used_citation_ids=list(result.get("used_citation_ids", [])),
        retrieval=_retrieval_for_persistence(retrieval),
        timing=dict(result.get("timing", {})),
        llm_provider=llm.get("provider"),
        llm_model=llm.get("model"),
        prompt_tokens=llm.get("prompt_tokens"),
        completion_tokens=llm.get("completion_tokens"),
        total_tokens=llm.get("total_tokens"),
    )


def store_error_result(
    repository: AppRepository,
    question: str,
    exc: Exception,
) -> AskRunRecord:
    return repository.create_ask_run(
        AskRunCreate(
            question=question,
            status="error",
            error_message=_safe_error_message(exc),
        )
    )


def _store_error_result_safely(
    repository: AppRepository,
    question: str,
    exc: Exception,
) -> None:
    try:
        store_error_result(repository, question, exc)
    except Exception:
        return


def build_ask_response(
    ask_run_id: str,
    result: dict[str, Any],
    include_debug: bool,
    conversation_id: str | None = None,
) -> AskResponse:
    retrieval = result.get("retrieval", {})
    debug_payload: dict[str, Any] = {}
    if include_debug:
        debug_payload = {
            "selected_context_chunks": retrieval.get("selected_context_chunks"),
            "excluded_chunks": retrieval.get("excluded_chunks"),
            "retrieved_chunks": retrieval.get("retrieved_chunks"),
            "answerability_supported": retrieval.get("answerability_supported"),
            "answerability_reason": retrieval.get("answerability_reason"),
            "answerability_query_domain_terms": retrieval.get(
                "answerability_query_domain_terms"
            ),
            "answerability_unsupported_domain_terms": retrieval.get(
                "answerability_unsupported_domain_terms"
            ),
            "answerability_retrieved_topics": retrieval.get("answerability_retrieved_topics"),
            "answerability_retrieved_subtopics": retrieval.get(
                "answerability_retrieved_subtopics"
            ),
            "answerability_top_source_titles": retrieval.get(
                "answerability_top_source_titles"
            ),
            "answerability_evidence_overlap_terms": retrieval.get(
                "answerability_evidence_overlap_terms"
            ),
            "answerability_aligned_topics": retrieval.get(
                "answerability_aligned_topics"
            ),
            "answerability_evidence_authority_ranks": retrieval.get(
                "answerability_evidence_authority_ranks"
            ),
            "answerability_decision_signals": retrieval.get(
                "answerability_decision_signals"
            ),
            "raw_question": retrieval.get("raw_question"),
            "contextual_retrieval_query": retrieval.get(
                "contextual_retrieval_query"
            ),
            "follow_up_detected": retrieval.get("follow_up_detected"),
            "follow_up_reason": retrieval.get("follow_up_reason"),
            "inherited_intent": retrieval.get("inherited_intent"),
            "active_task": retrieval.get("active_task"),
            "requested_fields": retrieval.get("requested_fields"),
            "collected_fields": retrieval.get("collected_fields"),
            "state_expired": retrieval.get("state_expired"),
            "domain_switch_detected": retrieval.get("domain_switch_detected"),
            "dialogue_outcome": retrieval.get("dialogue_outcome"),
        }
    guardrail_payload: dict[str, Any] = {
        "refused": bool(result.get("guardrails", {}).get("refused", False)),
        "reason": result.get("guardrails", {}).get("reason"),
        "warnings": list(result.get("guardrails", {}).get("warnings", [])),
    }
    if include_debug:
        guardrail_payload["metadata"] = dict(
            result.get("guardrails", {}).get("metadata", {})
        )

    return AskResponse(
        ask_run_id=ask_run_id,
        conversation_id=conversation_id,
        question=str(result.get("question", "")),
        answer=str(result.get("answer", "")),
        citations=list(result.get("citations", [])),
        guardrails=guardrail_payload,
        retrieval={
            "retrieval_mode": retrieval.get("retrieval_mode"),
            "retrieval_query": (
                retrieval.get("retrieval_query")
                if include_debug
                else result.get("question")
            ),
            "filters": dict(retrieval.get("filters", {})),
            "query_intent": dict(retrieval.get("query_intent", {})),
            "used_citation_ids": list(result.get("used_citation_ids", [])),
            "unused_context_citation_ids": list(
                result.get("unused_context_citation_ids", [])
            ),
            **debug_payload,
        },
        timing=dict(result.get("timing", {})),
        llm={
            "provider": result.get("llm", {}).get("provider"),
            "model": result.get("llm", {}).get("model"),
            "prompt_tokens": result.get("llm", {}).get("prompt_tokens"),
            "completion_tokens": result.get("llm", {}).get("completion_tokens"),
            "total_tokens": result.get("llm", {}).get("total_tokens"),
        },
    )


async def _stream_answer_events(
    request: AskRequest,
    generation_request: AskRequest,
    conversation_id: str | None,
    repository: AppRepository,
    answer_stream_generator: AnswerStreamGenerator,
    background_tasks: BackgroundTasks | None = None,
) -> AsyncIterator[str]:
    yield format_sse("status", {"stage": "received", "message": "Question received"})

    try:
        stream_events = answer_stream_generator(generation_request)
        async for stream_event in _iterate_stream_events(iter(stream_events)):
            if stream_event.event == "answer_final" and stream_event.result is not None:
                record = store_completed_answer(
                    repository,
                    generation_request,
                    conversation_id,
                    request.question,
                    stream_event.result,
                )
                _schedule_conversation_compaction(
                    background_tasks,
                    repository,
                    conversation_id,
                )
                final_citations = list(stream_event.result.get("citations", []))
                final_used_citation_ids = list(stream_event.result.get("used_citation_ids", []))
                final_data = {
                    **stream_event.data,
                    "citations": final_citations,
                    "used_citation_ids": final_used_citation_ids,
                    "conversation_id": conversation_id,
                }
                yield format_sse(stream_event.event, final_data)
                yield format_sse(
                    "done",
                    {
                        "ask_run_id": record.id,
                        "conversation_id": conversation_id,
                        "status": record.status,
                        "timing": dict(stream_event.result.get("timing", {})),
                        "citations": final_citations,
                        "used_citation_ids": final_used_citation_ids,
                        "usage": {
                            "prompt_tokens": stream_event.result.get("llm", {}).get(
                                "prompt_tokens"
                            ),
                            "completion_tokens": stream_event.result.get("llm", {}).get(
                                "completion_tokens"
                            ),
                            "total_tokens": stream_event.result.get("llm", {}).get(
                                "total_tokens"
                            ),
                        },
                    },
                )
                return
            yield format_sse(stream_event.event, stream_event.data)

        raise RuntimeError("Streaming answer ended before final answer was produced.")
    except Exception as exc:
        _store_error_result_safely(repository, request.question, exc)
        yield format_sse("sources", {"citations": []})
        yield format_sse(
            "error",
            {
                "message": "Answer generation failed.",
                "citations": [],
                "used_citation_ids": [],
            },
        )
        return


def _schedule_conversation_compaction(
    background_tasks: BackgroundTasks | None,
    repository: AppRepository,
    conversation_id: str | None,
) -> None:
    if background_tasks is None or conversation_id is None:
        return
    background_tasks.add_task(
        compact_conversation_in_background,
        repository,
        conversation_id,
    )


async def _iterate_stream_events(iterator: Iterator[Any]) -> AsyncIterator[Any]:
    while True:
        stream_event = _next_stream_event(iterator)
        if stream_event is _STREAM_END:
            return
        # The provider exposes a synchronous token iterator. Yield control after
        # each token so Starlette can flush the SSE frame before requesting the
        # next one, while avoiding thread-pool adapters that can buffer or hang.
        await asyncio.sleep(0)
        yield stream_event


def _next_stream_event(iterator: Iterator[Any]) -> Any:
    try:
        return next(iterator)
    except StopIteration:
        return _STREAM_END


def format_sse(event_name: str, data: dict[str, Any]) -> str:
    return (
        f"event: {event_name}\n"
        f"data: {json.dumps(data, sort_keys=True, separators=(',', ':'))}\n\n"
    )


def _safe_error_message(exc: Exception) -> str:
    message = str(exc).strip()
    if not message:
        message = exc.__class__.__name__
    return f"{exc.__class__.__name__}: {message[:300]}"


def _retrieval_for_persistence(retrieval: dict[str, Any]) -> dict[str, Any]:
    persisted = dict(retrieval)
    if not get_api_settings().store_debug:
        for key in ("excluded_chunks", "retrieved_chunks", "context_text"):
            persisted.pop(key, None)
    return persisted


def _dialogue_state_transition(
    generation_request: AskRequest,
    result: dict[str, Any],
) -> DialogueStateTransition:
    resolution = getattr(generation_request, "_dialogue_resolution", None)
    if not isinstance(resolution, DialogueResolution):
        return DialogueStateTransition()
    previous_payload = getattr(generation_request, "_dialogue_state_before", None)
    previous_state = (
        DialogueState.from_dict(previous_payload)
        if isinstance(previous_payload, dict)
        else None
    )
    changed, next_state = next_dialogue_state(previous_state, resolution, result)
    if not changed:
        return DialogueStateTransition()
    expected_revision = resolution.expected_state_revision
    if previous_state is None:
        expected_revision = 0
    if next_state is None:
        if expected_revision is None:
            return DialogueStateTransition()
        return DialogueStateTransition(
            action="delete",
            expected_revision=expected_revision,
        )
    next_state_payload = next_state.to_dict()
    if expected_revision is not None:
        next_state_payload["revision"] = (
            1 if expected_revision == 0 else expected_revision + 1
        )
    return DialogueStateTransition(
        action="upsert",
        state=next_state_payload,
        expected_revision=expected_revision,
    )
