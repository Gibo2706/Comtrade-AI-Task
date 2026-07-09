from src.generation.context_builder import build_context
from src.retrieval.models import SearchResult


def test_context_builder_selects_max_configured_chunks() -> None:
    results = [_result(index, score=0.80 - index * 0.01) for index in range(5)]

    context = build_context(
        "How do I request access?",
        results,
        max_chunks=2,
        max_context_chars=12000,
    )

    assert len(context.chunks) == 2
    assert "[1]" in context.context_text
    assert "[2]" in context.context_text
    assert "[3]" not in context.context_text


def test_context_builder_keeps_citation_metadata() -> None:
    context = build_context(
        "What should I do if I clicked a phishing link?",
        [_result(1, doc_id="int_internal_security_escalation_matrix", page_start=5, page_end=6)],
    )

    citation = context.citations[0]

    assert citation.citation_id == 1
    assert citation.chunk_id == "int_internal_security_escalation_matrix__p005__chunk001"
    assert citation.doc_id == "int_internal_security_escalation_matrix"
    assert citation.title == "Internal Security Escalation Matrix"
    assert citation.page_start == 5
    assert citation.page_end == 6


def test_context_builder_avoids_overlapping_chunks_from_same_document() -> None:
    results = [
        _result(1, doc_id="doc_a", page_start=1, page_end=2, score=0.90),
        _result(2, doc_id="doc_a", page_start=2, page_end=3, score=0.89),
        _result(3, doc_id="doc_b", page_start=2, page_end=3, score=0.88),
    ]

    context = build_context("How do I request access?", results, debug=True)

    assert [chunk.doc_id for chunk in context.chunks] == ["doc_a", "doc_b"]
    assert context.excluded_chunks[0].reason == "duplicate_or_overlapping_context"


def test_context_builder_prefers_topic_matched_sla_support_over_generic_nist() -> None:
    results = [
        _result(
            1,
            doc_id="pub_nist_sp_800_61r3",
            title="NIST SP 800-61 Rev. 3 Incident Response",
            topic="incident_response",
            authority_rank=2,
            score=0.92,
        ),
        _result(
            2,
            doc_id="int_internal_it_service_catalog",
            title="Internal IT Service Catalog",
            topic="it_service_catalog",
            authority_rank=1,
            score=0.88,
        ),
        _result(
            3,
            doc_id="pub_eu_oots_service_desk_sla",
            title="EU OOTS Service Desk SLA",
            topic="service_desk_sla",
            authority_rank=2,
            score=0.82,
        ),
    ]

    context = build_context(
        "What are P1 and P2 incidents?",
        results,
        max_chunks=2,
        max_context_chars=12000,
        debug=True,
    )

    assert [chunk.doc_id for chunk in context.chunks] == [
        "int_internal_it_service_catalog",
        "pub_eu_oots_service_desk_sla",
    ]
    assert any(
        chunk.doc_id == "pub_nist_sp_800_61r3"
        and chunk.reason
        in {"less_relevant_than_selected_supporting_source", "max_chunks_reached"}
        for chunk in context.excluded_chunks
    )


def test_context_builder_chooses_two_internal_security_chunks_before_public_support() -> None:
    results = _security_results_with_public_support()

    context = build_context(
        "What should I do if I clicked a phishing link?",
        results,
        max_chunks=2,
        max_context_chars=12000,
    )

    assert [chunk.doc_id for chunk in context.chunks] == [
        "int_internal_security_escalation_matrix",
        "int_internal_security_escalation_matrix",
    ]


def test_context_builder_adds_public_security_support_after_internal_core() -> None:
    results = _security_results_with_public_support()

    context = build_context(
        "What should I do if I clicked a phishing link?",
        results,
        max_chunks=3,
        max_context_chars=12000,
    )

    assert [chunk.doc_id for chunk in context.chunks] == [
        "int_internal_security_escalation_matrix",
        "int_internal_security_escalation_matrix",
        "pub_cisa_phishing_guidance",
    ]


def _security_results_with_public_support() -> list[SearchResult]:
    return [
        _result(
            1,
            doc_id="pub_cisa_phishing_guidance",
            title="CISA Phishing Guidance",
            topic="phishing",
            authority_rank=2,
            page_start=1,
            page_end=1,
            score=0.94,
        ),
        _result(
            2,
            doc_id="int_internal_security_escalation_matrix",
            title="Internal Security Escalation Matrix",
            topic="security_escalation",
            authority_rank=1,
            page_start=5,
            page_end=5,
            score=0.88,
        ),
        _result(
            3,
            doc_id="int_internal_security_escalation_matrix",
            title="Internal Security Escalation Matrix",
            topic="security_escalation",
            authority_rank=1,
            page_start=7,
            page_end=7,
            score=0.86,
        ),
    ]


def _result(
    index: int,
    doc_id: str = "int_internal_access_request_process",
    title: str | None = None,
    topic: str = "access_request",
    authority_rank: int = 1,
    page_start: int | None = None,
    page_end: int | None = None,
    score: float = 0.80,
) -> SearchResult:
    start = page_start if page_start is not None else index + 1
    end = page_end if page_end is not None else start
    return SearchResult(
        rank=index + 1,
        score=score,
        adjusted_score=score + 0.05,
        candidate_rank=index + 1,
        ranking_reasons=("topic_match_boost",),
        payload={
            "chunk_id": f"{doc_id}__p{start:03d}__chunk001",
            "doc_id": doc_id,
            "title": title
            or (
                "Internal Security Escalation Matrix"
                if doc_id == "int_internal_security_escalation_matrix"
                else "Internal Access Request Process"
            ),
            "source": f"{'internal' if authority_rank == 1 else 'public'}/{doc_id}.pdf",
            "source_url": None,
            "section": "Useful Section",
            "page_start": start,
            "page_end": end,
            "topic": topic,
            "confidentiality": "Internal" if authority_rank == 1 else "Public",
            "authority_rank": authority_rank,
            "text": f"Useful employee procedure context {index}.",
        },
    )
