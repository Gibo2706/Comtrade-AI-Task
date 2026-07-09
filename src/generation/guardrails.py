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
) -> GuardrailResult:
    results = list(retrieved_results)
    answerability = (
        assess_answerability(question, query_intent, results, context)
        if question and query_intent
        else None
    )
    metadata = answerability.to_metadata() if answerability else {}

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

    if not any(
        _passes_score_thresholds(result, min_vector_score, min_adjusted_score)
        for result in results
    ):
        return GuardrailResult(
            refused=True,
            reason="all_retrieval_scores_below_threshold",
            metadata=metadata,
        )

    if not context.chunks:
        return GuardrailResult(
            refused=True,
            reason="no_context_chunks_survived_selection",
            metadata=metadata,
        )

    if answerability and not answerability.supported:
        return GuardrailResult(
            refused=True,
            reason=answerability.reason,
            metadata=metadata,
        )

    return GuardrailResult(metadata=metadata)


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
    return result.score >= min_vector_score and adjusted_score >= min_adjusted_score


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
