import pytest

from src.generation.context_builder import build_context
from src.generation.guardrails import check_pre_generation_guardrails
from src.generation.models import BuiltContext
from src.retrieval.query_intent import classify_query
from src.retrieval.models import SearchResult


def test_guardrails_refuse_when_no_chunks_are_retrieved() -> None:
    result = check_pre_generation_guardrails(
        retrieved_results=[],
        context=BuiltContext(question="x", chunks=(), context_text=""),
        min_vector_score=0.25,
        min_adjusted_score=0.30,
    )

    assert result.refused is True
    assert result.reason == "retrieval_returned_no_chunks"


def test_guardrails_refuse_when_all_scores_are_below_thresholds() -> None:
    result = check_pre_generation_guardrails(
        retrieved_results=[_result(score=0.10, adjusted_score=0.20)],
        context=BuiltContext(question="x", chunks=(object(),), context_text="context"),  # type: ignore[arg-type]
        min_vector_score=0.25,
        min_adjusted_score=0.30,
    )

    assert result.refused is True
    assert result.reason == "all_retrieval_scores_below_threshold"


@pytest.mark.parametrize(
    "question",
    (
        "How can I get a company car here?",
        "What is the travel reimbursement policy?",
        "What is the cafeteria menu?",
        "Can I bring my dog to the office?",
        "What is the sales commission plan?",
        "How many vacation days do employees get?",
        "What is the office parking policy?",
    ),
)
def test_guardrails_refuse_unsupported_business_questions_before_llm(question: str) -> None:
    results = [_result(score=0.80, adjusted_score=0.85, topic="remote_access")]
    intent = classify_query(question)
    context = build_context(
        question=question,
        ranked_results=results,
        max_chunks=1,
        max_context_chars=2000,
        intent=intent,
    )

    result = check_pre_generation_guardrails(
        retrieved_results=results,
        context=context,
        min_vector_score=0.25,
        min_adjusted_score=0.30,
        question=question,
        query_intent=intent,
    )

    assert result.refused is True
    assert result.reason in {
        "unsupported_business_domain",
        "insufficient_topic_alignment",
    }
    assert result.metadata["answerability_supported"] is False
    assert result.metadata["answerability_top_source_titles"] == [
        "NIST Telework and Remote Access Security"
    ]


@pytest.mark.parametrize(
    ("question", "topic", "text"),
    (
        (
            "My laptop was stolen from my car. Who do I contact?",
            "security_escalation",
            (
                "Lost or stolen laptop incidents must be reported to Security "
                "Operations and the Service Desk."
            ),
        ),
        (
            "What should I do if malware appears on my laptop?",
            "security_escalation",
            (
                "Malware on a laptop is a security incident and should be "
                "reported to Security Operations."
            ),
        ),
        (
            "How do I request Figma?",
            "software_request",
            "Software requests such as Figma require a business justification and approval.",
        ),
        (
            "What are P1 and P2 incidents?",
            "service_desk_sla",
            "P1 and P2 incidents are high-priority IT Service Desk incident categories.",
        ),
        (
            "How do I request an MFA reset?",
            "mfa_authentication",
            "MFA reset requests are handled by the IT Service Desk.",
        ),
    ),
)
def test_guardrails_do_not_over_refuse_supported_neighbors(
    question: str,
    topic: str,
    text: str,
) -> None:
    results = [_result(score=0.80, adjusted_score=0.85, topic=topic, text=text)]
    intent = classify_query(question)
    context = build_context(
        question=question,
        ranked_results=results,
        max_chunks=1,
        max_context_chars=2000,
        intent=intent,
    )

    result = check_pre_generation_guardrails(
        retrieved_results=results,
        context=context,
        min_vector_score=0.25,
        min_adjusted_score=0.30,
        question=question,
        query_intent=intent,
    )

    assert result.refused is False
    assert result.metadata["answerability_supported"] is True


def _result(
    score: float,
    adjusted_score: float,
    topic: str = "access_request",
    text: str = "NIST remote access security guidance for telework and VPN use.",
) -> SearchResult:
    return SearchResult(
        rank=1,
        score=score,
        adjusted_score=adjusted_score,
        payload={
            "chunk_id": "chunk",
            "doc_id": "doc",
            "title": "NIST Telework and Remote Access Security",
            "source": "nist.pdf",
            "section": "Remote Access",
            "page_start": 1,
            "page_end": 1,
            "topic": topic,
            "text": text,
        },
    )
