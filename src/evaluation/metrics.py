from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from src.evaluation.dataset import EvaluationQuestion


@dataclass(frozen=True)
class RetrievalEvalItem:
    question: EvaluationQuestion
    returned_sources: tuple[str, ...]
    returned_scores: tuple[float, ...] = field(default_factory=tuple)
    latency_ms: int = 0
    timing: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class AnswerEvalItem:
    question: EvaluationQuestion
    answer: str
    citations: tuple[dict[str, Any], ...]
    refused: bool
    timing: dict[str, int] = field(default_factory=dict)


def retrieval_metrics(items: list[RetrievalEvalItem]) -> dict[str, Any]:
    total = len(items)
    if total == 0:
        return _empty_retrieval_metrics()
    return {
        "total_questions": total,
        "expected_source_hit_at_1": _rate(items, lambda item: _source_hit_at_k(item, 1)),
        "expected_source_hit_at_3": _rate(items, lambda item: _source_hit_at_k(item, 3)),
        "expected_source_hit_at_5": _rate(items, lambda item: _source_hit_at_k(item, 5)),
        "mrr": round(sum(_reciprocal_rank(item) for item in items) / total, 4),
        "internal_preference_rate": _internal_preference_rate(items),
        "no_answer_retrieval_low_score_rate": _no_answer_low_score_rate(items),
        "average_retrieval_latency_ms": _average([item.latency_ms for item in items]),
        "average_qdrant_search_ms": _average_timing(items, "qdrant_search_ms"),
        "average_lexical_ms": _average_timing(items, "lexical_ms"),
        "average_hybrid_total_ms": _average_timing(items, "hybrid_total_ms"),
    }


def answer_metrics(items: list[AnswerEvalItem]) -> dict[str, Any]:
    total = len(items)
    if total == 0:
        return _empty_answer_metrics()
    answer_expected = [item for item in items if item.question.expected_behavior == "answer"]
    refusal_expected = [item for item in items if item.question.expected_behavior == "refuse"]
    return {
        "total_questions": total,
        "expected_answer_accuracy": _rate(answer_expected, lambda item: not item.refused),
        "expected_refusal_accuracy": _rate(refusal_expected, lambda item: item.refused),
        "unsupported_refusal_accuracy": _rate(
            refusal_expected,
            lambda item: item.refused and not _unsupported_citation_leakage(item),
        ),
        "unsupported_citation_leakage_count": sum(
            1 for item in refusal_expected if _unsupported_citation_leakage(item)
        ),
        "expected_source_hit_rate": _rate(items, _answer_source_hit),
        "citation_presence_rate": _rate(answer_expected, lambda item: bool(item.citations)),
        "citation_validity_rate": _rate(items, _citations_have_doc_ids),
        "must_include_terms_rate": _rate(items, _must_include_terms_present),
        "must_not_include_violations": sum(_must_not_include_violation(item) for item in items),
        "no_answer_false_positive_count": sum(
            1
            for item in answer_expected
            if item.refused or _insufficient_context_phrase(item.answer)
        ),
        "average_total_latency_ms": _average_timing(items, "total_ms"),
        "average_llm_latency_ms": _average_timing(items, "llm_ms"),
        "average_qdrant_search_ms": _average_timing(items, "qdrant_search_ms"),
    }


def quality_gate_failures(metrics: dict[str, Any], gates: dict[str, float]) -> dict[str, dict[str, float]]:
    failures: dict[str, dict[str, float]] = {}
    for name, threshold in gates.items():
        value = metrics.get(name)
        if not isinstance(value, (int, float)):
            continue
        if float(value) < threshold:
            failures[name] = {"value": float(value), "threshold": threshold}
    return failures


def _source_hit_at_k(item: RetrievalEvalItem, k: int) -> bool:
    if item.question.expected_behavior == "refuse":
        return True
    expected = set(item.question.expected_sources)
    if not expected:
        return True
    return bool(expected.intersection(item.returned_sources[:k]))


def _reciprocal_rank(item: RetrievalEvalItem) -> float:
    if item.question.expected_behavior == "refuse":
        return 1.0
    expected = set(item.question.expected_sources)
    if not expected:
        return 0.0
    for index, source in enumerate(item.returned_sources, start=1):
        if source in expected:
            return 1.0 / index
    return 0.0


def _internal_preference_rate(items: list[RetrievalEvalItem]) -> float:
    procedural = [
        item
        for item in items
        if item.question.expected_behavior == "answer"
        and item.question.category
        in {
            "security_incident",
            "lost_device",
            "mfa",
            "software_request",
            "access_request",
            "service_desk_priority",
            "onboarding",
        }
    ]
    return _rate(procedural, lambda item: bool(item.returned_sources and item.returned_sources[0].startswith("int_")))


def _no_answer_low_score_rate(items: list[RetrievalEvalItem]) -> float:
    unsupported = [item for item in items if item.question.expected_behavior == "refuse"]
    return _rate(
        unsupported,
        lambda item: not item.returned_scores or max(item.returned_scores[:3]) < 0.35,
    )


def _answer_source_hit(item: AnswerEvalItem) -> bool:
    if item.question.expected_behavior == "refuse":
        return item.refused
    expected = set(item.question.expected_sources)
    if not expected:
        return True
    citation_doc_ids = {str(citation.get("doc_id") or "") for citation in item.citations}
    return bool(expected.intersection(citation_doc_ids))


def _citations_have_doc_ids(item: AnswerEvalItem) -> bool:
    if not item.citations:
        return item.question.expected_behavior == "refuse"
    return all(citation.get("doc_id") for citation in item.citations)


def _unsupported_citation_leakage(item: AnswerEvalItem) -> bool:
    if item.question.expected_behavior != "refuse":
        return False
    return bool(item.citations) or bool(re.search(r"\[\d+\]", item.answer))


def _must_include_terms_present(item: AnswerEvalItem) -> bool:
    terms = item.question.must_include_terms
    if not terms:
        return True
    answer = item.answer.casefold()
    return all(term.casefold() in answer for term in terms)


def _must_not_include_violation(item: AnswerEvalItem) -> int:
    answer = item.answer.casefold()
    return int(any(term.casefold() in answer for term in item.question.must_not_include_terms))


def _insufficient_context_phrase(answer: str) -> bool:
    normalized = answer.casefold()
    return "not have enough information" in normalized or "insufficient information" in normalized


def _average_timing(items: list[RetrievalEvalItem] | list[AnswerEvalItem], key: str) -> int | None:
    return _average([int(item.timing[key]) for item in items if isinstance(item.timing.get(key), (int, float))])


def _average(values: list[int]) -> int | None:
    if not values:
        return None
    return int(sum(values) / len(values))


def _rate(items: list[Any], predicate: Any) -> float:
    if not items:
        return 0.0
    return round(sum(1 for item in items if predicate(item)) / len(items), 4)


def _empty_retrieval_metrics() -> dict[str, Any]:
    return {
        "total_questions": 0,
        "expected_source_hit_at_1": 0.0,
        "expected_source_hit_at_3": 0.0,
        "expected_source_hit_at_5": 0.0,
        "mrr": 0.0,
        "internal_preference_rate": 0.0,
        "no_answer_retrieval_low_score_rate": 0.0,
        "average_retrieval_latency_ms": None,
        "average_qdrant_search_ms": None,
        "average_lexical_ms": None,
        "average_hybrid_total_ms": None,
    }


def _empty_answer_metrics() -> dict[str, Any]:
    return {
        "total_questions": 0,
        "expected_answer_accuracy": 0.0,
        "expected_refusal_accuracy": 0.0,
        "unsupported_refusal_accuracy": 0.0,
        "unsupported_citation_leakage_count": 0,
        "expected_source_hit_rate": 0.0,
        "citation_presence_rate": 0.0,
        "citation_validity_rate": 0.0,
        "must_include_terms_rate": 0.0,
        "must_not_include_violations": 0,
        "no_answer_false_positive_count": 0,
        "average_total_latency_ms": None,
        "average_llm_latency_ms": None,
        "average_qdrant_search_ms": None,
    }
