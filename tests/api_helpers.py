from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from src.generation.streaming import AnswerStreamEvent


def fake_answer_result(
    question: str,
    *,
    answer: str = "Report it to the service desk. [1]",
    refused: bool = False,
) -> dict[str, Any]:
    return {
        "question": question,
        "answer": answer,
        "citations": []
        if refused
        else [
            {
                "citation_id": 1,
                "chunk_id": "chunk-1",
                "doc_id": "doc-1",
                "title": "Internal Security Escalation Matrix",
                "source": "internal/internal_security_escalation_matrix.pdf",
                "source_url": None,
                "section": "Employee Instructions",
                "page_start": 5,
                "page_end": 6,
                "topic": "security_escalation",
                "confidentiality": "Internal",
                "authority_rank": 1,
            }
        ],
        "used_citation_ids": [] if refused else [1],
        "unused_context_citation_ids": [],
        "retrieval": {
            "query_intent": {"query_type": "security_incident"},
            "selected_context_chunks": [{"citation_id": 1, "chunk_id": "chunk-1"}],
            "retrieved_candidate_count": 1,
            "selected_context_chunk_count": 1,
            "answerability_supported": False if refused else True,
            "answerability_reason": "unsupported_business_domain" if refused else None,
            "answerability_query_domain_terms": ["company car"] if refused else [],
            "answerability_retrieved_topics": [],
            "answerability_retrieved_subtopics": [],
            "answerability_top_source_titles": [],
            "answerability_evidence_overlap_terms": [],
        },
        "guardrails": {
            "refused": refused,
            "reason": "unsupported_business_domain" if refused else None,
            "warnings": [],
            "metadata": {
                "answerability_supported": False,
                "answerability_reason": "unsupported_business_domain",
                "answerability_query_domain_terms": ["company car"],
                "answerability_retrieved_topics": [],
                "answerability_retrieved_subtopics": [],
                "answerability_top_source_titles": [],
                "answerability_evidence_overlap_terms": [],
            }
            if refused
            else {},
        },
        "timing": {
            "embedding_ms": 5,
            "qdrant_search_ms": 2,
            "post_ranking_ms": 1,
            "llm_ms": 10 if not refused else 0,
            "total_ms": 20,
        },
        "llm": {
            "provider": "fake",
            "model": "fake-model",
            "prompt_tokens": 10 if not refused else None,
            "completion_tokens": 8 if not refused else None,
            "total_tokens": 18 if not refused else None,
        },
        "query_embedding_cache": {},
        "latency_ms": 20,
    }


def override_answer_generator(app: Any, generator: Callable[[Any], dict[str, Any]]) -> None:
    from src.api.dependencies import get_answer_generator

    async def answer_generator_override() -> Callable[[Any], dict[str, Any]]:
        return generator

    app.dependency_overrides[get_answer_generator] = answer_generator_override


def fake_stream_events(
    question: str,
    *,
    deltas: tuple[str, ...] = ("Report", " it", " now. [1]"),
    refused: bool = False,
) -> Iterator[AnswerStreamEvent]:
    result = fake_answer_result(
        question,
        answer="".join(deltas)
        if not refused
        else (
            "I do not have enough information in the available knowledge base "
            "to answer that reliably."
        ),
        refused=refused,
    )
    yield AnswerStreamEvent(
        "status",
        {"stage": "retrieval", "message": "Retrieving relevant sources"},
    )
    yield AnswerStreamEvent("sources", {"citations": list(result.get("citations", []))})
    if refused:
        answer = str(result["answer"])
        yield AnswerStreamEvent("answer_delta", {"text": answer})
        yield AnswerStreamEvent("answer_final", {"text": answer}, result=result)
        return
    yield AnswerStreamEvent(
        "status",
        {"stage": "generation", "message": "Generating grounded answer"},
    )
    for delta in deltas:
        yield AnswerStreamEvent("answer_delta", {"text": delta})
    yield AnswerStreamEvent("answer_final", {"text": str(result["answer"])}, result=result)


def override_answer_stream_generator(
    app: Any,
    generator: Callable[[Any], Iterator[AnswerStreamEvent]],
) -> None:
    from src.api.dependencies import get_answer_stream_generator

    async def answer_stream_generator_override() -> Callable[[Any], Iterator[AnswerStreamEvent]]:
        return generator

    app.dependency_overrides[get_answer_stream_generator] = answer_stream_generator_override
