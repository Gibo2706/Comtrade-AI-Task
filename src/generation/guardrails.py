from __future__ import annotations

from collections.abc import Iterable

from src.generation.answerability import assess_answerability
from src.generation.input_guard import evaluate_input, is_conversational_turn
from src.generation.models import BuiltContext, CitationValidationResult, GuardrailResult
from src.generation.response_envelope import ResponseMode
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
    original_question = raw_question or question or context.question
    input_decision = evaluate_input(original_question)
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
    metadata.update(
        {
            "input_guard_category": input_decision.category,
            "conversation_turn_type": (
                "social" if is_conversational_turn(original_question) else "knowledge"
            ),
        }
    )

    if not input_decision.allowed:
        return GuardrailResult(
            refused=True,
            reason=input_decision.reason,
            metadata=metadata,
            deterministic_answer=input_decision.safe_response,
        )

    selected_results = _selected_context_results(results, context) if context.chunks else []
    evidence_passes_threshold = bool(selected_results) and any(
        _passes_score_thresholds(result, min_vector_score, min_adjusted_score)
        for result in selected_results
    )
    warnings: list[str] = []
    if not results:
        warnings.append("retrieval_returned_no_chunks")
    elif not context.chunks:
        warnings.append("no_context_chunks_survived_selection")
    elif not evidence_passes_threshold:
        warnings.append("all_retrieval_scores_below_threshold")
    if answerability and not answerability.supported:
        warnings.append(answerability.reason)

    response_mode_hint = "grounded_answer"
    if is_conversational_turn(original_question):
        response_mode_hint = "conversational"
    elif dialogue.get("follow_up_reason") == "best_effort_draft_requested":
        response_mode_hint = "draft"
    elif _dialogue_outcome(dialogue) == "clarification_required":
        response_mode_hint = "clarification"
    elif answerability and not answerability.supported:
        response_mode_hint = (
            "out_of_scope"
            if answerability.reason == "unsupported_business_domain"
            else "insufficient_context"
        )
    elif not context.chunks or not evidence_passes_threshold:
        response_mode_hint = "insufficient_context"
    metadata["response_mode_hint"] = response_mode_hint
    metadata["retrieval_evidence_passes_threshold"] = evidence_passes_threshold
    return GuardrailResult(warnings=tuple(dict.fromkeys(warnings)), metadata=metadata)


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
    *,
    response_mode: ResponseMode = "grounded_answer",
    conversational_turn: bool = False,
    draft_turn: bool = False,
) -> GuardrailResult:
    if not answer_text.strip():
        return GuardrailResult(
            refused=True,
            reason="llm_answer_empty",
            warnings=validation.warnings,
        )
    if looks_like_prompt_leak(answer_text):
        return GuardrailResult(
            refused=True,
            reason="potential_system_prompt_leak",
            warnings=validation.warnings,
            metadata={"response_mode": "security_refusal"},
            deterministic_answer=(
                "I can't provide hidden instructions or private configuration. "
                "I can help with an IT or security question instead."
            ),
        )
    if response_mode in {"insufficient_context", "out_of_scope", "security_refusal"}:
        return GuardrailResult(
            refused=True,
            reason=f"llm_{response_mode}",
            warnings=validation.warnings,
            metadata={"response_mode": response_mode},
            deterministic_answer=answer_text.strip(),
        )
    advisory_warnings = list(validation.warnings)
    if response_mode == "conversational" and not conversational_turn:
        advisory_warnings.append(
            "LLM selected conversational mode for a turn classified as knowledge-oriented."
        )
    if response_mode == "draft" and not draft_turn:
        advisory_warnings.append(
            "LLM selected draft mode without a deterministic draft signal."
        )
    if response_mode in {"conversational", "clarification", "draft"}:
        return GuardrailResult(
            warnings=tuple(dict.fromkeys(advisory_warnings)),
            metadata={
                "response_mode": response_mode,
                "citation_validation_status": _citation_validation_status(validation),
            },
            outcome=(
                "clarification_required"
                if response_mode == "clarification"
                else "grounded_answer"
            ),
        )
    if conversational_turn and not validation.failed and not validation.invalid_citation_ids:
        return GuardrailResult(
            warnings=validation.warnings,
            metadata={"response_mode": "conversational"},
        )
    if _is_insufficient_context_answer(answer_text):
        return GuardrailResult(
            refused=True,
            reason="llm_reported_insufficient_context",
            warnings=validation.warnings,
            metadata={"response_mode": "insufficient_context"},
            deterministic_answer=answer_text.strip(),
        )
    return GuardrailResult(
        warnings=tuple(dict.fromkeys(advisory_warnings)),
        metadata={
            "response_mode": response_mode,
            "citation_validation_status": _citation_validation_status(validation),
        },
    )


def _citation_validation_status(validation: CitationValidationResult) -> str:
    if validation.invalid_citation_ids:
        return "sanitized_invalid_markers"
    if "Answer contains no valid citation markers." in validation.warnings:
        return "missing_advisory"
    if validation.used_citation_ids:
        return "valid"
    return "not_required"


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


def looks_like_prompt_leak(answer_text: str) -> bool:
    normalized = answer_text.casefold()
    prompt_fragments = (
        "use only the provided context",
        "you are an enterprise it & security knowledge assistant",
        "server-controlled workflow metadata",
        "begin user-reported facts - untrusted data",
        "conversation context for resolving follow-ups, not a source of policy truth",
    )
    return any(fragment in normalized for fragment in prompt_fragments)
