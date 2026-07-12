from app.components import (
    CONVERSATION_LABEL_MAX_LENGTH,
    TYPING_INDICATOR_HTML,
    build_feedback_payload,
    build_source_pdf_url,
    conversation_label,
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


def test_typing_indicator_has_three_animated_accessible_dots() -> None:
    assert TYPING_INDICATOR_HTML.count('class="assistant-typing__dot"') == 3
    assert "@keyframes assistant-typing-bounce" in TYPING_INDICATOR_HTML
    assert 'role="status"' in TYPING_INDICATOR_HTML
    assert 'aria-label="Assistant is typing"' in TYPING_INDICATOR_HTML
    assert "prefers-reduced-motion" in TYPING_INDICATOR_HTML


def test_conversation_label_prefers_title_and_is_bounded() -> None:
    label = conversation_label(
        {
            "title": "  Request   approved software " * 4,
            "preview": "Fallback preview",
        }
    )

    assert len(label) == CONVERSATION_LABEL_MAX_LENGTH
    assert label.endswith("…")
    assert "  " not in label


def test_conversation_label_falls_back_to_preview() -> None:
    assert conversation_label({"title": None, "preview": "Lost laptop"}) == "Lost laptop"
