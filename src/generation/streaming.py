from __future__ import annotations

import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from src.config import get_env_bool
from src.generation.answer_service import (
    SearchFn,
    build_configured_provider,
    build_final_answer_result,
    build_messages,
    build_pre_generation_refusal_result,
    prepare_answer_run,
)
from src.generation.models import AnswerRunConfig
from src.llm.base import LLMProvider, LLMResponse


@dataclass(frozen=True)
class AnswerStreamEvent:
    event: str
    data: dict[str, Any]
    result: dict[str, Any] | None = None


def stream_answer_result(
    config: AnswerRunConfig,
    llm_provider: LLMProvider | None = None,
    search_fn: SearchFn | None = None,
) -> Iterator[AnswerStreamEvent]:
    yield AnswerStreamEvent(
        "status",
        {"stage": "retrieval", "message": "Retrieving relevant sources"},
    )
    prepared = prepare_answer_run(config, search_fn=search_fn)

    if prepared.pre_guardrail.refused:
        result = build_pre_generation_refusal_result(prepared)
        answer = str(result.get("answer", ""))
        yield AnswerStreamEvent("sources", {"citations": []})
        yield AnswerStreamEvent("answer_delta", {"text": answer})
        yield AnswerStreamEvent("answer_final", _answer_final_data(result), result=result)
        return

    yield AnswerStreamEvent(
        "sources",
        {"citations": [citation.to_dict() for citation in prepared.context_citations]},
    )
    yield AnswerStreamEvent(
        "status",
        {"stage": "generation", "message": "Generating grounded answer"},
    )

    provider = llm_provider or build_configured_provider()
    messages = build_messages(
        config.question,
        prepared.context.context_text,
        concise_answers=config.concise_answers,
        max_procedure_steps=config.max_procedure_steps,
        conversation_context=config.conversation_context,
    )

    deltas: list[str] = []
    usage: dict[str, Any] | None = None
    finish_reason: str | None = None
    raw_metadata: dict[str, Any] = {}

    with prepared.timer.stage("llm_ms"):
        llm_start = time.monotonic()
        if not get_env_bool("LLM_STREAMING_ENABLED", True):
            if not get_env_bool("LLM_STREAM_FALLBACK_TO_NON_STREAMING", False):
                raise RuntimeError(
                    "LLM streaming is disabled and non-streaming fallback is not enabled."
                )
            response = provider.generate(
                messages=messages,
                temperature=config.temperature,
                max_tokens=config.max_tokens,
            )
            for text in _fallback_chunks(response.content):
                deltas.append(text)
                yield AnswerStreamEvent("answer_delta", {"text": text})
            raw_metadata.update(response.raw_metadata)
            usage = _usage_from_response(response)
            llm_latency_ms = _elapsed_ms(llm_start)
        else:
            for delta in provider.stream_complete(
                messages=messages,
                temperature=config.temperature,
                max_tokens=config.max_tokens,
            ):
                usage = delta.usage or usage
                finish_reason = delta.finish_reason or finish_reason
                if delta.raw_metadata:
                    raw_metadata.update(delta.raw_metadata)
                if not delta.text:
                    continue
                deltas.append(delta.text)
                yield AnswerStreamEvent("answer_delta", {"text": delta.text})
            llm_latency_ms = _elapsed_ms(llm_start)

    content = "".join(deltas)
    if not content.strip():
        raise RuntimeError("Streaming LLM response did not include answer text.")

    raw_metadata["finish_reason"] = finish_reason
    if usage:
        raw_metadata["usage"] = usage
    response = LLMResponse(
        content=content,
        model=str(raw_metadata.get("model") or provider.model_name),
        prompt_tokens=_int_or_none((usage or {}).get("prompt_tokens")),
        completion_tokens=_int_or_none((usage or {}).get("completion_tokens")),
        total_tokens=_int_or_none((usage or {}).get("total_tokens")),
        raw_metadata={key: value for key, value in raw_metadata.items() if value is not None},
    )

    result = build_final_answer_result(
        prepared=prepared,
        provider=provider,
        response=response,
        llm_latency_ms=llm_latency_ms,
    )
    yield AnswerStreamEvent("answer_final", _answer_final_data(result), result=result)


def _fallback_chunks(text: str) -> Iterator[str]:
    words = text.split(" ")
    for index, word in enumerate(words):
        prefix = "" if index == 0 else " "
        yield f"{prefix}{word}"


def _usage_from_response(response: LLMResponse) -> dict[str, Any]:
    return {
        "prompt_tokens": response.prompt_tokens,
        "completion_tokens": response.completion_tokens,
        "total_tokens": response.total_tokens,
    }


def _answer_final_data(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "text": str(result.get("answer", "")),
        "citations": list(result.get("citations", [])),
        "used_citation_ids": list(result.get("used_citation_ids", [])),
    }


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _elapsed_ms(start_time: float) -> int:
    return int((time.monotonic() - start_time) * 1000)
