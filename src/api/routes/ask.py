from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from src.api.dependencies import (
    AnswerGenerator,
    AnswerStreamGenerator,
    get_answer_generator,
    get_answer_stream_generator,
    get_repository,
)
from src.api.schemas import AskRequest, AskResponse
from src.config import get_env_bool, get_env_int
from src.generation.conversation_memory import (
    build_conversation_context,
    expand_follow_up_query,
)
from src.storage.models import (
    AskRunCreate,
    AskRunRecord,
    ConversationCreate,
    ConversationMessageCreate,
)
from src.storage.repositories import AppRepository


router = APIRouter()


@router.post("/ask", response_model=AskResponse, response_model_exclude_none=True)
async def ask(
    request: AskRequest,
    repository: AppRepository = Depends(get_repository),
    answer_generator: AnswerGenerator = Depends(get_answer_generator),
) -> AskResponse:
    generation_request, conversation_id = prepare_request_with_conversation_context(
        repository,
        request,
    )
    try:
        result = answer_generator(generation_request)
        record = store_answer_result(repository, request.question, result)
        store_conversation_messages(repository, conversation_id, record.id, request.question, result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        store_error_result(repository, request.question, exc)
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
    repository: AppRepository = Depends(get_repository),
    answer_stream_generator: AnswerStreamGenerator = Depends(get_answer_stream_generator),
) -> StreamingResponse:
    generation_request, conversation_id = prepare_request_with_conversation_context(
        repository,
        request,
    )
    return StreamingResponse(
        _stream_answer_events(
            request,
            generation_request,
            conversation_id,
            repository,
            answer_stream_generator,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


def prepare_request_with_conversation_context(
    repository: AppRepository,
    request: AskRequest,
) -> tuple[AskRequest, str | None]:
    if not request.conversation_id or not get_env_bool("CONVERSATION_MEMORY_ENABLED", True):
        return request, None

    conversation = repository.create_conversation(
        ConversationCreate(conversation_id=request.conversation_id)
    )
    recent_messages = repository.list_recent_conversation_messages(
        conversation.id,
        limit=get_env_int("CONVERSATION_MEMORY_MAX_TURNS", 6) * 2,
    )
    conversation_context = build_conversation_context(
        recent_messages,
        max_turns=get_env_int("CONVERSATION_MEMORY_MAX_TURNS", 6),
    )
    retrieval_query = expand_follow_up_query(request.question, recent_messages)
    generation_request = request.model_copy()
    generation_request._conversation_context = list(conversation_context)
    generation_request._retrieval_query = retrieval_query
    return generation_request, conversation.id


def store_answer_result(
    repository: AppRepository,
    question: str,
    result: dict[str, Any],
) -> AskRunRecord:
    guardrails = result.get("guardrails", {})
    retrieval = result.get("retrieval", {})
    llm = result.get("llm", {})
    refused = bool(guardrails.get("refused", False))
    return repository.create_ask_run(
        AskRunCreate(
            question=question,
            answer=str(result.get("answer", "")),
            status="refused" if refused else "success",
            guardrail_refused=refused,
            guardrail_reason=guardrails.get("reason"),
            query_intent=retrieval.get("query_intent"),
            citations=list(result.get("citations", [])),
            used_citation_ids=list(result.get("used_citation_ids", [])),
            retrieval=dict(retrieval),
            timing=dict(result.get("timing", {})),
            llm_provider=llm.get("provider"),
            llm_model=llm.get("model"),
            prompt_tokens=llm.get("prompt_tokens"),
            completion_tokens=llm.get("completion_tokens"),
            total_tokens=llm.get("total_tokens"),
        )
    )


def store_conversation_messages(
    repository: AppRepository,
    conversation_id: str | None,
    ask_run_id: str,
    question: str,
    result: dict[str, Any],
) -> None:
    if not conversation_id:
        return
    repository.add_conversation_message(
        ConversationMessageCreate(
            conversation_id=conversation_id,
            role="user",
            content=question,
            ask_run_id=ask_run_id,
        )
    )
    repository.add_conversation_message(
        ConversationMessageCreate(
            conversation_id=conversation_id,
            role="assistant",
            content=str(result.get("answer", "")),
            ask_run_id=ask_run_id,
            citations=list(result.get("citations", [])),
            timing=dict(result.get("timing", {})),
        )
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
            "retrieval_query": retrieval.get("retrieval_query"),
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
) -> AsyncIterator[str]:
    yield format_sse("status", {"stage": "received", "message": "Question received"})

    try:
        for stream_event in answer_stream_generator(generation_request):
            if stream_event.event == "answer_final" and stream_event.result is not None:
                record = store_answer_result(repository, request.question, stream_event.result)
                store_conversation_messages(
                    repository,
                    conversation_id,
                    record.id,
                    request.question,
                    stream_event.result,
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
        store_error_result(repository, request.question, exc)
        yield format_sse("error", {"message": "Answer generation failed."})
        return


def format_sse(event_name: str, data: dict[str, Any]) -> str:
    return (
        f"event: {event_name}\n"
        f"data: {json.dumps(data, sort_keys=True, separators=(',', ':'))}\n\n"
    )


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return format_sse(event, data)


def _safe_error_message(exc: Exception) -> str:
    message = str(exc).strip()
    if not message:
        message = exc.__class__.__name__
    return f"{exc.__class__.__name__}: {message[:300]}"
