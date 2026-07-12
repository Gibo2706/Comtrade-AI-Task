from __future__ import annotations

from collections.abc import Iterable

from src.generation.answerability import assess_answerability
from src.generation.models import BuiltContext, CitationValidationResult, GuardrailResult
from src.retrieval.models import QueryIntent, SearchResult


INSUFFICIENT_CONTEXT_ANSWER = (
    "I do not have enough information in the available knowledge base to answer that reliably."
)


def check_pre_generation_guardrails(
    retrieved_results: Iterable[SearchResult],
    context: BuiltContext,
    min_vector_score: float,
    min_adjusted_score: float,
    question: str | None = None,
    query_intent: QueryIntent | None = None,
    *,
    raw_question: str | None = None,
    contextual_question: str | None = None,
    dialogue_context: dict[str, object] | None = None,
) -> GuardrailResult:
    results = list(retrieved_results)
    dialogue = dialogue_context or {}
    answerability_question = contextual_question or question
    answerability = (
        assess_answerability(
            answerability_question,
            query_intent,
            results,
            context,
            raw_question=raw_question or question,
            contextual_question=answerability_question,
            dialogue_context=dialogue,
        )
        if answerability_question and query_intent
        else None
    )
    metadata = answerability.to_metadata() if answerability else {}
    metadata.update(_score_diagnostics(results))
    metadata.update(_dialogue_diagnostics(dialogue))

    if answerability and answerability.reason == "unsupported_business_domain":
        return GuardrailResult(
            refused=True,
            reason=answerability.reason,
            metadata=metadata,
        )

    if not results:
        return GuardrailResult(
            refused=True,
            reason="retrieval_returned_no_chunks",
            metadata=metadata,
        )

    if not context.chunks:
        return GuardrailResult(
            refused=True,
            reason="no_context_chunks_survived_selection",
            metadata=metadata,
        )

    selected_results = _selected_context_results(results, context)
    if not any(
        _passes_score_thresholds(result, min_vector_score, min_adjusted_score)
        for result in selected_results
    ):
        return GuardrailResult(
            refused=True,
            reason="all_retrieval_scores_below_threshold",
            metadata=metadata,
        )

    if answerability and not answerability.supported:
        return GuardrailResult(
            refused=True,
            reason=answerability.reason,
            metadata=metadata,
        )

    if _dialogue_outcome(dialogue) == "clarification_required":
        clarification = str(dialogue.get("clarification_question") or "").strip()
        if not clarification:
            clarification = "What additional task details can you confirm?"
        return GuardrailResult(
            refused=False,
            reason="dialogue_clarification_required",
            metadata=metadata,
            outcome="clarification_required",
            deterministic_answer=clarification,
        )

    return GuardrailResult(metadata=metadata)


def _selected_context_results(
    results: list[SearchResult],
    context: BuiltContext,
) -> list[SearchResult]:
    selected_chunk_ids = {
        chunk.chunk_id
        for chunk in context.chunks
        if getattr(chunk, "chunk_id", "")
    }
    return [
        result
        for result in results
        if str(result.payload.get("chunk_id") or "") in selected_chunk_ids
    ]


def check_post_generation_guardrails(
    answer_text: str,
    validation: CitationValidationResult,
) -> GuardrailResult:
    if not answer_text.strip():
        return GuardrailResult(
            refused=True,
            reason="llm_answer_empty",
            warnings=validation.warnings,
        )
    if _is_insufficient_context_answer(answer_text):
        return GuardrailResult(
            refused=True,
            reason="llm_reported_insufficient_context",
            warnings=validation.warnings,
        )
    if "Answer contains no valid citation markers." in validation.warnings:
        return GuardrailResult(
            refused=True,
            reason="required_citations_missing",
            warnings=validation.warnings,
        )
    if validation.failed:
        return GuardrailResult(
            refused=True,
            reason="citation_validation_failed",
            warnings=validation.warnings,
        )
    return GuardrailResult(warnings=validation.warnings)


def _passes_score_thresholds(
    result: SearchResult,
    min_vector_score: float,
    min_adjusted_score: float,
) -> bool:
    adjusted_score = result.adjusted_score if result.adjusted_score is not None else result.score
    if adjusted_score < min_adjusted_score:
        return False

    # Vector similarity is an absolute signal only when it actually exists.
    # Lexical BM25 and hybrid RRF values are normalized per query and are useful
    # for ordering, not as calibrated confidence probabilities.
    if result.vector_score is not None:
        return result.vector_score >= min_vector_score
    if result.retrieval_source == "vector":
        return result.score >= min_vector_score
    return True


def _score_diagnostics(results: list[SearchResult]) -> dict[str, object]:
    if not results:
        return {
            "retrieval_score_semantics": "none",
            "top_base_retrieval_score": None,
            "top_vector_similarity": None,
        }
    top_result = results[0]
    semantics = {
        "vector": "vector_similarity",
        "lexical": "normalized_lexical_ranking_score",
        "hybrid": "normalized_rrf_ranking_score",
    }.get(top_result.retrieval_source, "base_retrieval_score")
    return {
        "retrieval_score_semantics": semantics,
        "top_base_retrieval_score": top_result.score,
        "top_vector_similarity": top_result.vector_score,
        "top_adjusted_retrieval_score": (
            top_result.adjusted_score
            if top_result.adjusted_score is not None
            else top_result.score
        ),
    }


def _dialogue_outcome(dialogue_context: dict[str, object]) -> str:
    outcome = str(dialogue_context.get("dialogue_outcome") or "grounded_answer")
    if outcome in {
        "grounded_answer",
        "clarification_required",
        "unsupported_refusal",
    }:
        return outcome
    return "unsupported_refusal"


def _dialogue_diagnostics(dialogue_context: dict[str, object]) -> dict[str, object]:
    if not dialogue_context:
        return {
            "dialogue_requested_outcome": "grounded_answer",
            "dialogue_active_task": None,
            "dialogue_follow_up_detected": False,
            "dialogue_domain_switch_detected": False,
        }
    return {
        "dialogue_requested_outcome": _dialogue_outcome(dialogue_context),
        "dialogue_active_task": dialogue_context.get("active_task"),
        "dialogue_follow_up_detected": bool(
            dialogue_context.get("follow_up_detected")
        ),
        "dialogue_domain_switch_detected": bool(
            dialogue_context.get("domain_switch_detected")
        ),
    }


def _is_insufficient_context_answer(answer_text: str) -> bool:
    normalized = answer_text.casefold()
    phrases = (
        "not enough information",
        "insufficient information",
        "cannot answer",
        "can't answer",
        "do not have enough information",
        "don't have enough information",
        "not supported by the context",
    )
    return any(phrase in normalized for phrase in phrases)
