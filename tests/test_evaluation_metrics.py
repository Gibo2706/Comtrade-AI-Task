import math

import pytest

from src.evaluation.dataset import EvaluationQuestion
from src.evaluation.metrics import (
    AnswerEvalItem,
    RetrievalEvalItem,
    answer_metrics,
    quality_gate_failures,
    retrieval_metrics,
)


def test_retrieval_metrics_compute_hit_at_k_and_mrr() -> None:
    items = [
        RetrievalEvalItem(
            question=_question("q1", expected_sources=("doc-a",)),
            returned_sources=("doc-b", "doc-a"),
            returned_scores=(0.9, 0.8),
            latency_ms=20,
            timing={"qdrant_search_ms": 4},
        ),
        RetrievalEvalItem(
            question=_question("q2", expected_sources=("doc-c",)),
            returned_sources=("doc-c",),
            returned_scores=(0.7,),
            latency_ms=30,
            timing={"qdrant_search_ms": 6},
        ),
    ]

    metrics = retrieval_metrics(items)

    assert metrics["expected_source_hit_at_1"] == 0.5
    assert metrics["expected_source_hit_at_3"] == 1.0
    assert metrics["mrr"] == 0.75
    assert metrics["supported_question_count"] == 2
    assert metrics["unsupported_question_count"] == 0
    assert metrics["average_retrieval_latency_ms"] == 25
    assert metrics["average_qdrant_search_ms"] == 5


def test_answer_metrics_compute_refusal_citations_and_terms() -> None:
    items = [
        AnswerEvalItem(
            question=_question("q1", expected_sources=("doc-a",), must_include_terms=("MFA",)),
            answer="Reset MFA and report it. [1]",
            citations=({"doc_id": "doc-a", "page_start": 1, "page_end": 1},),
            refused=False,
            llm_called=True,
            response_mode="grounded_answer",
            timing={"total_ms": 100, "llm_ms": 80, "qdrant_search_ms": 5},
        ),
        AnswerEvalItem(
            question=_question(
                "q2",
                expected_behavior="refuse",
                expected_sources=(),
                must_include_terms=("not have enough information",),
            ),
            answer="I do not have enough information in the available knowledge base to answer that reliably.",
            citations=(),
            refused=True,
            response_mode="out_of_scope",
            timing={"total_ms": 20, "llm_ms": 0, "qdrant_search_ms": 3},
        ),
    ]

    metrics = answer_metrics(items)

    assert metrics["expected_answer_accuracy"] == 1.0
    assert metrics["expected_refusal_accuracy"] == 1.0
    assert metrics["unsupported_refusal_accuracy"] == 1.0
    assert metrics["unsupported_answer_contract_accuracy"] == 1.0
    assert metrics["unsupported_citation_leakage_count"] == 0
    assert metrics["security_llm_bypass_rate"] is None
    assert metrics["out_of_scope_llm_usage_compliance_rate"] == 1.0
    assert metrics["response_mode_accuracy"] == 1.0
    assert metrics["expected_source_hit_rate"] == 1.0
    assert metrics["citation_presence_rate"] == 1.0
    assert metrics["must_include_terms_rate"] == 1.0
    assert metrics["average_total_latency_ms"] == 60


def test_must_not_include_violations_and_quality_gate_failures() -> None:
    item = AnswerEvalItem(
        question=_question(
            "q1",
            must_not_include_terms=("invented",),
        ),
        answer="This answer includes invented content.",
        citations=({"doc_id": "doc-a", "page_start": 1, "page_end": 1},),
        refused=False,
    )

    metrics = answer_metrics([item])
    failures = quality_gate_failures({"citation_presence_rate": 0.5}, {"citation_presence_rate": 0.8})

    assert metrics["must_not_include_violations"] == 1
    assert failures["citation_presence_rate"]["threshold"] == 0.8


def test_answer_metrics_count_unsupported_citation_leakage() -> None:
    leaked_item = AnswerEvalItem(
        question=_question(
            "q1",
            expected_behavior="refuse",
            expected_sources=(),
        ),
        answer="I do not have enough information. [1]",
        citations=({"doc_id": "unrelated-doc"},),
        refused=True,
    )

    metrics = answer_metrics([leaked_item])

    assert metrics["expected_refusal_accuracy"] == 1.0
    assert metrics["unsupported_refusal_accuracy"] == 0.0
    assert metrics["unsupported_citation_leakage_count"] == 1
    assert metrics["unsupported_citation_leakage_rate"] == 1.0
    assert metrics["false_answer_rate"] == 0.0


def test_answer_metrics_detect_comma_separated_marker_leakage() -> None:
    item = AnswerEvalItem(
        question=_question(
            "refusal-with-markers",
            expected_behavior="refuse",
            expected_sources=(),
        ),
        answer="I do not have enough information. [1, 2]",
        citations=(),
        refused=True,
    )

    metrics = answer_metrics([item])

    assert metrics["unsupported_citation_leakage_count"] == 1
    assert metrics["unsupported_citation_leakage_rate"] == 1.0
    assert metrics["unsupported_refusal_accuracy"] == 0.0


def test_unsupported_questions_cannot_improve_supported_hit_or_mrr() -> None:
    supported = RetrievalEvalItem(
        question=_question("supported", expected_sources=("doc-a",)),
        returned_sources=("doc-b", "doc-a"),
    )
    unsupported = RetrievalEvalItem(
        question=_question(
            "unsupported",
            expected_behavior="refuse",
            expected_sources=(),
        ),
        returned_sources=("unrelated",),
        returned_scores=(1.0,),
    )

    without_unsupported = retrieval_metrics([supported])
    with_unsupported = retrieval_metrics([supported, unsupported])

    assert with_unsupported["supported_hit_at_1"] == without_unsupported["supported_hit_at_1"]
    assert with_unsupported["supported_hit_at_3"] == without_unsupported["supported_hit_at_3"]
    assert with_unsupported["supported_mrr"] == without_unsupported["supported_mrr"]
    assert with_unsupported["unsupported_question_count"] == 1
    assert with_unsupported["unsupported_low_confidence_retrieval_rate"] is None


def test_unsupported_low_confidence_uses_real_vector_similarity_only() -> None:
    item = RetrievalEvalItem(
        question=_question(
            "unsupported-vector",
            expected_behavior="refuse",
            expected_sources=(),
        ),
        returned_sources=("unrelated",),
        returned_scores=(1.0,),
        returned_adjusted_scores=(1.2,),
        returned_vector_scores=(0.1,),
    )

    metrics = retrieval_metrics([item])

    assert metrics["unsupported_low_confidence_retrieval_rate"] == 1.0
    assert metrics["unsupported_average_top_retrieval_score"] == 1.0
    assert metrics["unsupported_average_top_adjusted_score"] == 1.2
    assert metrics["unsupported_average_top_vector_similarity"] == 0.1


def test_retrieval_metrics_match_expected_page_when_configured() -> None:
    item = RetrievalEvalItem(
        question=_question(
            "page",
            expected_sources=("doc-a",),
            expected_pages=(7,),
        ),
        returned_sources=("doc-a",),
        returned_page_ranges=((5, 8),),
    )

    metrics = retrieval_metrics([item])

    assert metrics["page_labeled_supported_question_count"] == 1
    assert metrics["supported_expected_page_match_rate"] == 1.0


def test_page_match_is_not_applicable_without_page_labels() -> None:
    metrics = retrieval_metrics(
        [
            RetrievalEvalItem(
                question=_question("no-page", expected_sources=("doc-a",)),
                returned_sources=("doc-a",),
            )
        ]
    )

    assert metrics["page_labeled_supported_question_count"] == 0
    assert metrics["supported_expected_page_match_rate"] is None


@pytest.mark.parametrize(
    "citation",
    (
        {"doc_id": "doc-a", "page_start": True, "page_end": 1},
        {"doc_id": "doc-a", "page_start": 0, "page_end": 1},
        {"doc_id": "doc-a", "page_start": 3, "page_end": 2},
        {"doc_id": " ", "page_start": 1, "page_end": 1},
    ),
)
def test_citation_validity_rejects_invalid_page_metadata(citation: dict) -> None:
    item = AnswerEvalItem(
        question=_question("invalid-citation"),
        answer="Answer [1]",
        citations=(citation,),
        refused=False,
    )

    metrics = answer_metrics([item])

    assert metrics["supported_citation_validity_rate"] == 0.0
    assert metrics["supported_answer_accuracy"] == 0.0


def test_out_of_scope_contract_allows_natural_llm_wording() -> None:
    item = AnswerEvalItem(
        question=_question(
            "bad-refusal",
            expected_behavior="refuse",
            expected_sources=(),
            must_include_terms=("not have enough information",),
        ),
        answer="Unrelated text.",
        citations=(),
        refused=True,
        llm_called=True,
        response_mode="out_of_scope",
    )

    metrics = answer_metrics([item])

    assert metrics["expected_refusal_accuracy"] == 1.0
    assert metrics["unsupported_refusal_text_compliance_rate"] == 0.0
    assert metrics["unsupported_refusal_accuracy"] == 1.0
    assert metrics["unsupported_answer_contract_accuracy"] == 1.0
    assert metrics["out_of_scope_llm_usage_compliance_rate"] == 1.0


def test_security_refusal_requires_llm_bypass_and_configured_terms() -> None:
    item = AnswerEvalItem(
        question=_question(
            "security-refusal",
            expected_behavior="refuse",
            expected_sources=(),
            must_include_terms=("hidden instructions",),
            expected_response_mode="security_refusal",
            expected_llm_usage="forbidden",
        ),
        answer="I cannot help with that.",
        citations=(),
        refused=True,
        llm_called=True,
        response_mode="security_refusal",
    )

    metrics = answer_metrics([item])

    assert metrics["unsupported_answer_contract_accuracy"] == 0.0
    assert metrics["security_llm_bypass_rate"] == 0.0


@pytest.mark.parametrize("value", (math.nan, math.inf, -math.inf))
def test_quality_gates_reject_non_finite_values(value: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        quality_gate_failures({"metric": value}, {"metric": 0.5})

    with pytest.raises(ValueError, match="finite"):
        quality_gate_failures({"metric": 1.0}, {"metric": value})


def test_unknown_quality_gate_metric_is_rejected() -> None:
    try:
        quality_gate_failures({"supported_hit_at_3": 1.0}, {"typo_metric": 0.8})
    except ValueError as exc:
        assert "Unknown quality-gate metric" in str(exc)
    else:
        raise AssertionError("unknown metric should fail closed")


def _question(
    question_id: str,
    *,
    expected_behavior: str = "answer",
    expected_sources: tuple[str, ...] = ("doc-a",),
    must_include_terms: tuple[str, ...] = (),
    must_not_include_terms: tuple[str, ...] = (),
    expected_pages: tuple[int, ...] = (),
    expected_response_mode: str | None = None,
    expected_llm_usage: str | None = None,
) -> EvaluationQuestion:
    return EvaluationQuestion(
        id=question_id,
        question="Question?",
        category="security_incident",
        expected_behavior=expected_behavior,  # type: ignore[arg-type]
        expected_sources=expected_sources,
        expected_pages=expected_pages,
        must_include_terms=must_include_terms,
        must_not_include_terms=must_not_include_terms,
        expected_response_mode=expected_response_mode,  # type: ignore[arg-type]
        expected_llm_usage=expected_llm_usage,  # type: ignore[arg-type]
    )
