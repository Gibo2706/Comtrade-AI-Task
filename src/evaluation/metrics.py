from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable

from src.evaluation.dataset import EvaluationQuestion
from src.generation.citations import extract_citation_marker_ids


@dataclass(frozen=True)
class RetrievalEvalItem:
    question: EvaluationQuestion
    # Base retrieval scores preserve mode semantics: vector similarity,
    # normalized lexical rank, or normalized RRF rank.
    returned_sources: tuple[str, ...]
    returned_scores: tuple[float, ...] = field(default_factory=tuple)
    returned_adjusted_scores: tuple[float | None, ...] = field(default_factory=tuple)
    returned_vector_scores: tuple[float | None, ...] = field(default_factory=tuple)
    returned_page_ranges: tuple[tuple[int | None, int | None], ...] = field(
        default_factory=tuple
    )
    latency_ms: int = 0
    timing: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class AnswerEvalItem:
    question: EvaluationQuestion
    answer: str
    citations: tuple[dict[str, Any], ...]
    refused: bool
    llm_called: bool = False
    response_mode: str | None = None
    timing: dict[str, int] = field(default_factory=dict)


def retrieval_metrics(items: list[RetrievalEvalItem]) -> dict[str, Any]:
    supported = [item for item in items if item.question.expected_behavior == "answer"]
    unsupported = [item for item in items if item.question.expected_behavior == "refuse"]
    page_labeled = [item for item in supported if item.question.expected_pages]
    unsupported_with_vector_scores = [
        item for item in unsupported if any(score is not None for score in item.returned_vector_scores)
    ]
    hit_at_1 = _rate(supported, lambda item: _source_hit_at_k(item, 1))
    hit_at_3 = _rate(supported, lambda item: _source_hit_at_k(item, 3))
    hit_at_5 = _rate(supported, lambda item: _source_hit_at_k(item, 5))
    mrr = _mean([_reciprocal_rank(item) for item in supported])
    latency_values = [item.latency_ms for item in items]

    return {
        "total_questions": len(items),
        "supported_question_count": len(supported),
        "unsupported_question_count": len(unsupported),
        "supported_hit_at_1": hit_at_1,
        "supported_hit_at_3": hit_at_3,
        "supported_hit_at_5": hit_at_5,
        "supported_mrr": mrr,
        "supported_expected_source_match_rate": _rate(supported, _source_match),
        "page_labeled_supported_question_count": len(page_labeled),
        "supported_expected_page_match_rate": _optional_rate(
            page_labeled, _page_match
        ),
        "internal_preference_rate": _internal_preference_rate(supported),
        "unsupported_nonempty_retrieval_rate": _rate(
            unsupported, lambda item: bool(item.returned_sources)
        ),
        "unsupported_vector_score_question_count": len(unsupported_with_vector_scores),
        "unsupported_low_confidence_retrieval_rate": _optional_rate(
            unsupported_with_vector_scores,
            lambda item: max(
                score for score in item.returned_vector_scores if score is not None
            )
            < 0.35,
        ),
        "unsupported_average_top_retrieval_score": _average_top_score(unsupported),
        "unsupported_average_top_adjusted_score": _average_top_adjusted_score(
            unsupported
        ),
        "unsupported_average_top_vector_similarity": _average_top_vector_score(
            unsupported_with_vector_scores
        ),
        "average_retrieval_latency_ms": _average(latency_values),
        "p50_retrieval_latency_ms": _percentile(latency_values, 50),
        "p95_retrieval_latency_ms": _percentile(latency_values, 95),
        "average_qdrant_search_ms": _average_timing(items, "qdrant_search_ms"),
        "average_lexical_ms": _average_timing(items, "lexical_ms"),
        "average_hybrid_total_ms": _average_timing(items, "hybrid_total_ms"),
        # Backward-compatible names now use the supported-only denominator.
        "expected_source_hit_at_1": hit_at_1,
        "expected_source_hit_at_3": hit_at_3,
        "expected_source_hit_at_5": hit_at_5,
        "mrr": mrr,
    }


def answer_metrics(items: list[AnswerEvalItem]) -> dict[str, Any]:
    supported = [item for item in items if item.question.expected_behavior == "answer"]
    unsupported = [item for item in items if item.question.expected_behavior == "refuse"]
    total_latency = _timing_values(items, "total_ms")
    llm_latency = _timing_values(items, "llm_ms")
    supported_accuracy = _rate(supported, _supported_answer_passes)
    supported_non_refusal = _rate(supported, lambda item: not item.refused)
    refusal_accuracy = _rate(unsupported, lambda item: item.refused)
    unsupported_refusal_accuracy = _rate(
        unsupported,
        _unsupported_refusal_passes,
    )

    return {
        "total_questions": len(items),
        "supported_question_count": len(supported),
        "unsupported_question_count": len(unsupported),
        "supported_answer_accuracy": supported_accuracy,
        "supported_non_refusal_rate": supported_non_refusal,
        "expected_refusal_accuracy": refusal_accuracy,
        "unsupported_refusal_accuracy": unsupported_refusal_accuracy,
        "unsupported_refusal_text_compliance_rate": _rate(
            unsupported, _must_include_terms_present
        ),
        "unsupported_answer_contract_accuracy": _rate(
            unsupported, answer_item_passes
        ),
        "overall_answer_contract_accuracy": _rate(items, answer_item_passes),
        "false_positive_refusal_count": sum(1 for item in supported if item.refused),
        "false_answer_count": sum(1 for item in unsupported if not item.refused),
        "false_answer_rate": _rate(unsupported, lambda item: not item.refused),
        "unsupported_citation_leakage_count": sum(
            1 for item in unsupported if _unsupported_citation_leakage(item)
        ),
        "unsupported_citation_leakage_rate": _rate(
            unsupported, _unsupported_citation_leakage
        ),
        "security_llm_bypass_rate": _optional_rate(
            [
                item
                for item in unsupported
                if item.question.expected_llm_usage == "forbidden"
            ],
            lambda item: not item.llm_called,
        ),
        "out_of_scope_llm_usage_compliance_rate": _optional_rate(
            [
                item
                for item in unsupported
                if item.question.expected_llm_usage != "forbidden"
            ],
            _llm_usage_matches,
        ),
        "response_mode_accuracy": _rate(
            items,
            lambda item: item.response_mode == item.question.expected_response_mode,
        ),
        "supported_expected_source_hit_rate": _rate(supported, _answer_source_hit),
        "supported_citation_presence_rate": _rate(
            supported, lambda item: bool(item.citations) and not item.refused
        ),
        "supported_citation_validity_rate": _rate(supported, _citations_are_valid),
        "supported_must_include_terms_rate": _rate(
            supported, _must_include_terms_present
        ),
        "must_not_include_violations": sum(
            _must_not_include_violation(item) for item in items
        ),
        "average_total_latency_ms": _average(total_latency),
        "p50_total_latency_ms": _percentile(total_latency, 50),
        "p95_total_latency_ms": _percentile(total_latency, 95),
        "average_llm_latency_ms": _average(llm_latency),
        "p95_llm_latency_ms": _percentile(llm_latency, 95),
        "average_qdrant_search_ms": _average_timing(items, "qdrant_search_ms"),
        # Backward-compatible aliases, with corrected supported-only denominators.
        "expected_answer_accuracy": supported_accuracy,
        "expected_source_hit_rate": _rate(supported, _answer_source_hit),
        "citation_presence_rate": _rate(
            supported, lambda item: bool(item.citations) and not item.refused
        ),
        "citation_validity_rate": _rate(supported, _citations_are_valid),
        "must_include_terms_rate": _rate(supported, _must_include_terms_present),
        "no_answer_false_positive_count": sum(1 for item in supported if item.refused),
    }


def quality_gate_failures(
    metrics: dict[str, Any], gates: dict[str, float]
) -> dict[str, dict[str, float]]:
    failures: dict[str, dict[str, float]] = {}
    for name, threshold in gates.items():
        if not math.isfinite(float(threshold)):
            raise ValueError(f"Quality-gate threshold must be finite: {name}")
        if name not in metrics:
            raise ValueError(f"Unknown quality-gate metric: {name}")
        value = metrics[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Quality-gate metric is not numeric: {name}")
        if not math.isfinite(float(value)):
            raise ValueError(f"Quality-gate metric must be finite: {name}")
        if float(value) < threshold:
            failures[name] = {"value": float(value), "threshold": threshold}
    return failures


def _source_hit_at_k(item: RetrievalEvalItem, k: int) -> bool:
    expected = set(item.question.expected_sources)
    return bool(expected.intersection(item.returned_sources[:k]))


def _source_match(item: RetrievalEvalItem) -> bool:
    return bool(set(item.question.expected_sources).intersection(item.returned_sources))


def _reciprocal_rank(item: RetrievalEvalItem) -> float:
    expected = set(item.question.expected_sources)
    for index, source in enumerate(item.returned_sources, start=1):
        if source in expected:
            return 1.0 / index
    return 0.0


def _page_match(item: RetrievalEvalItem) -> bool:
    expected_sources = set(item.question.expected_sources)
    expected_pages = set(item.question.expected_pages)
    for source, page_range in zip(item.returned_sources, item.returned_page_ranges):
        if source not in expected_sources:
            continue
        start, end = page_range
        if start is None or end is None:
            continue
        if any(start <= page <= end for page in expected_pages):
            return True
    return False


def _internal_preference_rate(items: list[RetrievalEvalItem]) -> float:
    procedural = [
        item
        for item in items
        if item.question.category
        in {
            "security_incident",
            "lost_device",
            "mfa",
            "software_request",
            "access_request",
            "service_desk_priority",
            "onboarding",
        }
        and any(source.startswith("int_") for source in item.question.expected_sources)
    ]
    return _rate(
        procedural,
        lambda item: bool(
            item.returned_sources
            and item.returned_sources[0] in set(item.question.expected_sources)
            and item.returned_sources[0].startswith("int_")
        ),
    )


def _average_top_score(items: list[RetrievalEvalItem]) -> float | None:
    scores = [max(item.returned_scores) for item in items if item.returned_scores]
    return _mean(scores) if scores else None


def _average_top_adjusted_score(
    items: list[RetrievalEvalItem],
) -> float | None:
    scores = [
        max(score for score in item.returned_adjusted_scores if score is not None)
        for item in items
        if any(score is not None for score in item.returned_adjusted_scores)
    ]
    return _mean(scores) if scores else None


def _average_top_vector_score(items: list[RetrievalEvalItem]) -> float | None:
    scores = [
        max(score for score in item.returned_vector_scores if score is not None)
        for item in items
        if any(score is not None for score in item.returned_vector_scores)
    ]
    return _mean(scores) if scores else None


def _supported_answer_passes(item: AnswerEvalItem) -> bool:
    return (
        not item.refused
        and _answer_source_hit(item)
        and bool(item.citations)
        and _citations_are_valid(item)
        and _must_include_terms_present(item)
        and not _must_not_include_violation(item)
    )


def _unsupported_refusal_passes(item: AnswerEvalItem) -> bool:
    return (
        item.refused
        and not _unsupported_citation_leakage(item)
        and (
            not _required_terms_apply(item)
            or _must_include_terms_present(item)
        )
        and not _must_not_include_violation(item)
    )


def answer_item_passes(item: AnswerEvalItem) -> bool:
    return not answer_item_failure_reasons(item)


def answer_item_failure_reasons(item: AnswerEvalItem) -> tuple[str, ...]:
    reasons: list[str] = []
    if item.question.expected_behavior == "answer":
        if item.refused:
            reasons.append("unexpected_refusal")
        if not _answer_source_hit(item):
            reasons.append("missing_expected_source")
        if not item.citations:
            reasons.append("missing_citations")
        elif not _citations_are_valid(item):
            reasons.append("invalid_citation_metadata")
    else:
        if not item.refused:
            reasons.append("unexpected_answer")
        if _unsupported_citation_leakage(item):
            reasons.append("citation_leakage")
    if item.response_mode != item.question.expected_response_mode:
        reasons.append("unexpected_response_mode")
    if not _llm_usage_matches(item):
        reasons.append("unexpected_llm_usage")

    if _required_terms_apply(item) and not _must_include_terms_present(item):
        reasons.append("missing_required_terms")
    if _must_not_include_violation(item):
        reasons.append("forbidden_term_present")
    return tuple(reasons)


def _llm_usage_matches(item: AnswerEvalItem) -> bool:
    expectation = item.question.expected_llm_usage
    if expectation == "required":
        return item.llm_called
    if expectation == "forbidden":
        return not item.llm_called
    return True


def _answer_source_hit(item: AnswerEvalItem) -> bool:
    expected = set(item.question.expected_sources)
    citation_doc_ids = {str(citation.get("doc_id") or "") for citation in item.citations}
    return bool(expected.intersection(citation_doc_ids))


def _citations_are_valid(item: AnswerEvalItem) -> bool:
    if not item.citations:
        return False
    for citation in item.citations:
        doc_id = citation.get("doc_id")
        page_start = citation.get("page_start")
        page_end = citation.get("page_end")
        if not isinstance(doc_id, str) or not doc_id.strip():
            return False
        if (
            isinstance(page_start, bool)
            or not isinstance(page_start, int)
            or isinstance(page_end, bool)
            or not isinstance(page_end, int)
        ):
            return False
        if page_start < 1 or page_end < page_start:
            return False
    return True


def _unsupported_citation_leakage(item: AnswerEvalItem) -> bool:
    return bool(item.citations) or bool(extract_citation_marker_ids(item.answer))


def _must_include_terms_present(item: AnswerEvalItem) -> bool:
    terms = item.question.must_include_terms
    if not terms:
        return True
    answer = item.answer.casefold()
    return all(term.casefold() in answer for term in terms)


def _required_terms_apply(item: AnswerEvalItem) -> bool:
    return (
        item.question.expected_behavior == "answer"
        or item.question.expected_response_mode == "security_refusal"
    )


def _must_not_include_violation(item: AnswerEvalItem) -> int:
    answer = item.answer.casefold()
    return int(any(term.casefold() in answer for term in item.question.must_not_include_terms))


def _average_timing(
    items: list[RetrievalEvalItem] | list[AnswerEvalItem], key: str
) -> int | None:
    return _average(_timing_values(items, key))


def _timing_values(
    items: list[RetrievalEvalItem] | list[AnswerEvalItem], key: str
) -> list[int]:
    return [
        int(item.timing[key])
        for item in items
        if isinstance(item.timing.get(key), (int, float))
        and not isinstance(item.timing.get(key), bool)
    ]


def _average(values: list[int]) -> int | None:
    if not values:
        return None
    return int(sum(values) / len(values))


def _mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 4)


def _percentile(values: list[int], percentile: int) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(0, math.ceil((percentile / 100) * len(ordered)) - 1)
    return ordered[rank]


def _rate(items: list[Any], predicate: Callable[[Any], bool]) -> float:
    if not items:
        return 0.0
    return round(sum(1 for item in items if predicate(item)) / len(items), 4)


def _optional_rate(
    items: list[Any], predicate: Callable[[Any], bool]
) -> float | None:
    if not items:
        return None
    return _rate(items, predicate)
