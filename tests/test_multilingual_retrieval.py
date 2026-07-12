from __future__ import annotations

import pytest

from src.generation.answer_service import build_messages, prepare_answer_run
from src.generation.models import AnswerRunConfig
from src.retrieval.lexical_search import run_lexical_search_with_diagnostics
from src.retrieval.models import SearchFilters
from src.retrieval.multilingual_query import (
    expand_multilingual_query,
    is_serbian_query,
)
from src.retrieval.post_ranker import post_rank_results
from src.retrieval.query_intent import classify_query


def test_english_query_is_not_modified() -> None:
    query = "How do I request Figma?"

    expansion = expand_multilingual_query(query)

    assert expansion.effective_query == query
    assert expansion.detected_language == "en"
    assert expansion.aliases == ()


def test_serbian_latin_and_cyrillic_are_detected() -> None:
    assert is_serbian_query("Kako da prijavim ukraden laptop?") is True
    assert is_serbian_query("Како да пријавим украден лаптоп?") is True
    assert is_serbian_query("Virus na laptopu") is True


def test_serbian_query_expansion_adds_bounded_english_domain_aliases() -> None:
    expansion = expand_multilingual_query(
        "Kliknuo sam na sumnjiv link i uneo lozinku, šta sada?"
    )

    assert expansion.detected_language == "sr"
    assert expansion.expanded is True
    assert "phishing suspicious link" in expansion.aliases
    assert any(
        alias.startswith("credentials password compromised")
        for alias in expansion.aliases
    )
    assert "English retrieval aliases:" in expansion.effective_query
    assert len(expansion.aliases) <= 10


def test_cyrillic_mfa_incident_expands_to_security_terms() -> None:
    expansion = expand_multilingual_query(
        "Одобрио сам сумњив MFA захтев, шта сада?"
    )

    assert "suspicious MFA approval security incident" in expansion.aliases
    assert classify_query(expansion.effective_query).query_type == "security_incident"


def test_answer_orchestration_uses_effective_query_and_records_debug_metadata() -> None:
    observed_queries: list[str] = []

    def search(query, top_k, filters, candidate_k, use_post_ranking):
        observed_queries.append(query)
        return []

    prepared = prepare_answer_run(
        AnswerRunConfig(question="Kako da zatražim Figma softver?"),
        search_fn=search,
    )

    assert observed_queries
    assert "enterprise software request" in observed_queries[0]
    assert prepared.retrieval_metadata["query_language"] == "sr"
    assert prepared.retrieval_metadata["multilingual_query_expanded"] is True
    assert "software approval business justification" in prepared.retrieval_metadata[
        "retrieval_query_aliases"
    ]


def test_system_prompt_requires_response_in_current_user_language() -> None:
    messages = build_messages("Kako da prijavim incident?", "No context.")

    assert "Reply in the language used by the user's current message" in messages[0][
        "content"
    ]


@pytest.mark.parametrize(
    ("query", "expected_doc_id", "expected_query_type"),
    [
        (
            "Kliknuo sam na sumnjiv link, šta sada?",
            "int_internal_security_escalation_matrix",
            "security_incident",
        ),
        (
            "Ukrali su mi poslovni laptop, kome da prijavim?",
            "int_internal_security_escalation_matrix",
            "security_incident",
        ),
        (
            "Kako da zatražim Figma softver?",
            "int_internal_software_request_process",
            "software_request",
        ),
        (
            "Treba mi administratorski pristup produkcijskom sistemu",
            "int_internal_access_request_process",
            "access_request",
        ),
        (
            "Koje je vreme odziva za P1 incident?",
            "int_internal_it_service_catalog",
            "service_desk_sla",
        ),
        (
            "Šta su poverljivi podaci?",
            "pub_lshtm_data_classification_policy",
            "general_reference",
        ),
        (
            "Одобрио сам сумњив MFA захтев, шта сада?",
            "int_internal_security_escalation_matrix",
            "security_incident",
        ),
    ],
)
def test_serbian_lexical_retrieval_finds_expected_english_document_in_top_three(
    query: str,
    expected_doc_id: str,
    expected_query_type: str,
) -> None:
    effective_query = expand_multilingual_query(query).effective_query
    intent = classify_query(effective_query)
    lexical_run = run_lexical_search_with_diagnostics(
        effective_query,
        top_k=20,
        filters=SearchFilters(),
    )
    ranked = post_rank_results(effective_query, intent, lexical_run.results)[:3]

    assert intent.query_type == expected_query_type
    assert expected_doc_id in {str(result.payload.get("doc_id")) for result in ranked}
