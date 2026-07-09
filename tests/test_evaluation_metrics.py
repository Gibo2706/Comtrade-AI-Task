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
    assert metrics["average_retrieval_latency_ms"] == 25
    assert metrics["average_qdrant_search_ms"] == 5


def test_answer_metrics_compute_refusal_citations_and_terms() -> None:
    items = [
        AnswerEvalItem(
            question=_question("q1", expected_sources=("doc-a",), must_include_terms=("MFA",)),
            answer="Reset MFA and report it. [1]",
            citations=({"doc_id": "doc-a"},),
            refused=False,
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
            timing={"total_ms": 20, "llm_ms": 0, "qdrant_search_ms": 3},
        ),
    ]

    metrics = answer_metrics(items)

    assert metrics["expected_answer_accuracy"] == 1.0
    assert metrics["expected_refusal_accuracy"] == 1.0
    assert metrics["unsupported_refusal_accuracy"] == 1.0
    assert metrics["unsupported_citation_leakage_count"] == 0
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
        citations=({"doc_id": "doc-a"},),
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


def _question(
    question_id: str,
    *,
    expected_behavior: str = "answer",
    expected_sources: tuple[str, ...] = ("doc-a",),
    must_include_terms: tuple[str, ...] = (),
    must_not_include_terms: tuple[str, ...] = (),
) -> EvaluationQuestion:
    return EvaluationQuestion(
        id=question_id,
        question="Question?",
        category="security_incident",
        expected_behavior=expected_behavior,  # type: ignore[arg-type]
        expected_sources=expected_sources,
        must_include_terms=must_include_terms,
        must_not_include_terms=must_not_include_terms,
    )
