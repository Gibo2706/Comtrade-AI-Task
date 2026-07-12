from dataclasses import replace

import pytest

from src.generation.answerability import assess_answerability
from src.generation.context_builder import build_context
from src.generation.guardrails import check_pre_generation_guardrails
from src.generation.models import BuiltContext, ContextChunk
from src.retrieval.query_intent import classify_query
from src.retrieval.models import SearchResult


def test_guardrails_keep_no_chunks_as_llm_diagnostic() -> None:
    result = check_pre_generation_guardrails(
        retrieved_results=[],
        context=BuiltContext(question="valid question", chunks=(), context_text=""),
        min_vector_score=0.25,
        min_adjusted_score=0.30,
        question="valid question",
    )

    assert result.refused is False
    assert "retrieval_returned_no_chunks" in result.warnings
    assert result.metadata["response_mode_hint"] == "insufficient_context"


def test_guardrails_keep_low_scores_as_llm_diagnostic() -> None:
    result = check_pre_generation_guardrails(
        retrieved_results=[_result(score=0.10, adjusted_score=0.20)],
        context=BuiltContext(question="valid question", chunks=(object(),), context_text="context"),  # type: ignore[arg-type]
        min_vector_score=0.25,
        min_adjusted_score=0.30,
        question="valid question",
    )

    assert result.refused is False
    assert "all_retrieval_scores_below_threshold" in result.warnings


def test_supported_workflow_clarification_precedes_generic_retrieval_refusal() -> None:
    question = "I need additional access."
    clarification = (
        "Please provide the system or resource, the requested access level, "
        "and the business justification."
    )

    result = check_pre_generation_guardrails(
        retrieved_results=[],
        context=BuiltContext(question=question, chunks=(), context_text=""),
        min_vector_score=0.25,
        min_adjusted_score=0.30,
        question=question,
        query_intent=classify_query(question),
        raw_question=question,
        contextual_question=question,
        dialogue_context={
            "active_task": "collect_access_request_details",
            "dialogue_outcome": "clarification_required",
            "clarification_question": clarification,
            "domain_switch_detected": False,
        },
    )

    assert result.refused is False
    assert result.reason is None
    assert result.outcome == "grounded_answer"
    assert result.deterministic_answer is None
    assert result.metadata["response_mode_hint"] == "clarification"
    assert result.metadata["dialogue_active_task"] == (
        "collect_access_request_details"
    )
    assert result.metadata["dialogue_requested_outcome"] == (
        "clarification_required"
    )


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
        "When is payroll processed this month?",
        "What are the building opening hours on Saturday?",
        "What is the procurement threshold for office furniture?",
    ),
)
def test_guardrails_pass_unsupported_business_questions_to_llm_with_hint(question: str) -> None:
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

    assert result.refused is False
    assert "unsupported_business_domain" in result.warnings
    assert result.metadata["response_mode_hint"] == "out_of_scope"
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
            "I entered my password on a suspicious site. What now?",
            "security_escalation",
            (
                "A suspicious site may capture work credentials and must be "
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
        (
            "My company tablet was stolen. Who should I notify?",
            "security_escalation",
            "Lost or stolen company devices must be reported to Security Operations.",
        ),
        (
            "What if my lost device contained customer data?",
            "security_escalation",
            "Customer data on a lost device requires immediate Security escalation.",
        ),
        (
            "How is temporary production access approved?",
            "access_request",
            "Temporary production access requires manager and system-owner approval.",
        ),
        (
            "What is the process for non-standard software?",
            "software_request",
            "Non-standard software requires justification, approval, and security review.",
        ),
        (
            "Which requests can the Service Desk handle?",
            "it_service_catalog",
            "The IT Service Desk handles incidents, service requests, and device support.",
        ),
        (
            "What are the main incident response functions?",
            "incident_response",
            (
                "Cybersecurity incident response uses preparation, detection, "
                "response, and recovery functions."
            ),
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
    assert result.metadata["answerability_decision_signals"]


def test_hybrid_low_vector_similarity_is_not_hidden_by_normalized_rrf_score() -> None:
    result = _result(score=1.0, adjusted_score=1.05, topic="security_escalation")
    result = replace(
        result,
        retrieval_source="hybrid",
        retrieval_sources=("vector", "lexical"),
        vector_score=0.01,
        rrf_score=0.03,
    )
    question = "What should I do if malware appears on my laptop?"
    intent = classify_query(question)
    context = build_context(
        question=question,
        ranked_results=[result],
        max_chunks=1,
        max_context_chars=2000,
        intent=intent,
    )

    guardrail = check_pre_generation_guardrails(
        retrieved_results=[result],
        context=context,
        min_vector_score=0.25,
        min_adjusted_score=0.30,
        question=question,
        query_intent=intent,
    )

    assert guardrail.refused is False
    assert "all_retrieval_scores_below_threshold" in guardrail.warnings
    assert guardrail.metadata["response_mode_hint"] == "insufficient_context"
    assert guardrail.metadata["top_base_retrieval_score"] == 1.0
    assert guardrail.metadata["top_vector_similarity"] == 0.01


def test_answerability_alignment_uses_selected_context_not_excluded_candidates() -> None:
    selected = _result(
        score=0.85,
        adjusted_score=0.90,
        topic="remote_access_vpn_byod",
        text="VPN guidance for remote work.",
        chunk_id="selected-remote",
    )
    excluded = _result(
        score=0.80,
        adjusted_score=0.85,
        topic="incident_response",
        text="Incident response preparation guidance.",
        chunk_id="excluded-incident",
    )
    question = "What is incident response?"
    context = BuiltContext(
        question=question,
        chunks=(ContextChunk.from_search_result(1, selected),),
        context_text="selected remote evidence",
    )

    result = assess_answerability(
        question,
        classify_query(question),
        [selected, excluded],
        context,
    )

    assert "incident_response" in result.retrieved_topics
    assert result.aligned_topics == ()
    assert result.supported is False


def test_score_gate_requires_selected_context_evidence_to_pass() -> None:
    high_unselected = _result(
        score=0.90,
        adjusted_score=0.95,
        topic="remote_access_vpn_byod",
        chunk_id="high-unselected",
    )
    low_selected = _result(
        score=0.10,
        adjusted_score=0.20,
        topic="software_request",
        text="Figma software requests require approval.",
        chunk_id="low-selected",
    )
    question = "How do I request Figma?"
    context = BuiltContext(
        question=question,
        chunks=(ContextChunk.from_search_result(1, low_selected),),
        context_text="low-scoring selected evidence",
    )

    guardrail = check_pre_generation_guardrails(
        retrieved_results=[high_unselected, low_selected],
        context=context,
        min_vector_score=0.25,
        min_adjusted_score=0.30,
        question=question,
        query_intent=classify_query(question),
    )

    assert guardrail.refused is False
    assert "all_retrieval_scores_below_threshold" in guardrail.warnings


@pytest.mark.parametrize(
    ("question", "topic", "text"),
    (
        (
            "How do I renew my driver license?",
            "software_request",
            "A software license request requires manager approval.",
        ),
        (
            "How do I install a wall-mounted shelf?",
            "software_request",
            "Install software only after it is approved.",
        ),
        (
            "I forgot my bank password. What is the reset process?",
            "mfa_authentication",
            "Reset a work password through the IT Service Desk.",
        ),
        (
            "What is the incident response process for a workplace injury?",
            "incident_response",
            "The security incident response process covers cyber events.",
        ),
    ),
)
def test_ambiguous_it_terms_do_not_make_unrelated_questions_answerable(
    question: str,
    topic: str,
    text: str,
) -> None:
    result = _result(
        score=0.85,
        adjusted_score=0.90,
        topic=topic,
        text=text,
    )
    intent = classify_query(question)
    context = build_context(
        question=question,
        ranked_results=[result],
        max_chunks=1,
        max_context_chars=2000,
        intent=intent,
    )

    guardrail = check_pre_generation_guardrails(
        retrieved_results=[result],
        context=context,
        min_vector_score=0.25,
        min_adjusted_score=0.30,
        question=question,
        query_intent=intent,
    )

    assert guardrail.refused is False
    assert "insufficient_topic_alignment" in guardrail.warnings
    assert guardrail.metadata["response_mode_hint"] == "insufficient_context"


def _result(
    score: float,
    adjusted_score: float,
    topic: str = "access_request",
    text: str = "NIST remote access security guidance for telework and VPN use.",
    chunk_id: str = "chunk",
) -> SearchResult:
    return SearchResult(
        rank=1,
        score=score,
        adjusted_score=adjusted_score,
        payload={
            "chunk_id": chunk_id,
            "doc_id": "doc",
            "title": "NIST Telework and Remote Access Security",
            "source": "nist.pdf",
            "section": "Remote Access",
            "page_start": 1,
            "page_end": 1,
            "topic": topic,
            "authority_rank": 1,
            "text": text,
        },
        vector_score=score,
    )
