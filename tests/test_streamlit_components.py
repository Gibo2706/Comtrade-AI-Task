from app.components import (
    build_feedback_payload,
    build_source_pdf_url,
    format_timing_caption,
    visible_source_citation_ids,
)


def test_build_source_pdf_url_uses_backend_source_endpoint() -> None:
    url = build_source_pdf_url(
        "http://localhost:8000/",
        {
            "doc_id": "int_internal_security_escalation_matrix",
            "page_start": 5,
            "source_url": "local://data/raw/internal/internal_security_escalation_matrix.md",
        },
    )

    assert (
        url
        == "http://localhost:8000/sources/int_internal_security_escalation_matrix/pdf#page=5"
    )


def test_build_source_pdf_url_ignores_local_source_url_without_doc_id() -> None:
    assert (
        build_source_pdf_url(
            "http://localhost:8000",
            {"source_url": "local://data/raw/internal/internal_security_escalation_matrix.md"},
        )
        is None
    )


def test_format_timing_caption() -> None:
    caption = format_timing_caption(
        {"total_ms": 12800, "qdrant_search_ms": 23, "llm_ms": 12700}
    )

    assert caption == "Generated in 12.8s · Qdrant search 23ms · LLM 12.7s"


def test_build_feedback_payload() -> None:
    assert build_feedback_payload("ask-1", "up", "") == {
        "ask_run_id": "ask-1",
        "rating": "up",
        "comment": None,
    }


def test_visible_source_citation_ids_uses_final_citation_list_only() -> None:
    final_citations = [{"citation_id": 1}]

    assert visible_source_citation_ids(final_citations) == [1]
