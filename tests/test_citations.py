from src.generation.citations import (
    extract_citation_marker_ids,
    format_source_line,
    format_sources,
    select_citations_by_ids,
    validate_citation_markers,
)
from src.generation.models import Citation


def test_citation_formatter_produces_source_line() -> None:
    citation = _citation()

    line = format_source_line(citation)

    assert line == (
        '[1] Internal Security Escalation Matrix - pages 5-6 - section '
        '"8. Example Employee Instructions" - internal/internal_security_escalation_matrix.pdf'
    )


def test_citation_validator_removes_invalid_ids() -> None:
    citation = _citation()

    validation = validate_citation_markers("Report the incident [1]. Do not cite this [9].", [citation])

    assert validation.answer_text == "Report the incident [1]. Do not cite this ."
    assert validation.used_citation_ids == (1,)
    assert validation.invalid_citation_ids == (9,)
    assert validation.failed is False


def test_citation_validator_warns_when_answer_has_no_citations() -> None:
    validation = validate_citation_markers("Report the incident to the service desk.", [_citation()])

    assert "Answer contains no valid citation markers." in validation.warnings


def test_citation_validator_removes_internal_source_id_marker_but_keeps_numeric_citation() -> None:
    validation = validate_citation_markers(
        "Follow these steps [int_internal_security_escalation_matrix] [1].",
        [_citation()],
    )

    assert validation.answer_text == "Follow these steps [1]."
    assert validation.used_citation_ids == (1,)
    assert "Removed internal source identifier markers" in validation.warnings[0]


def test_sources_render_only_used_citations() -> None:
    citations = [_citation(1), _citation(2), _citation(3)]

    used = select_citations_by_ids(citations, extract_citation_marker_ids("Use [1] and [3]."))
    rendered = format_sources(used)

    assert "[1] Internal Security Escalation Matrix" in rendered
    assert "[2] Internal Security Escalation Matrix" not in rendered
    assert "[3] Internal Security Escalation Matrix" in rendered


def test_sources_preserve_first_citation_appearance_order() -> None:
    citations = [_citation(1), _citation(2), _citation(3)]

    used = select_citations_by_ids(citations, extract_citation_marker_ids("Use [3] before [1]."))
    rendered = format_sources(used)

    assert rendered.index("[3] Internal Security Escalation Matrix") < rendered.index(
        "[1] Internal Security Escalation Matrix"
    )


def test_citation_validator_supports_comma_separated_markers() -> None:
    validation = validate_citation_markers("Report it [1, 2].", [_citation(1), _citation(2)])

    assert validation.answer_text == "Report it [1, 2]."
    assert validation.used_citation_ids == (1, 2)


def _citation(citation_id: int = 1) -> Citation:
    return Citation(
        citation_id=citation_id,
        chunk_id=f"int_internal_security_escalation_matrix__p005__chunk{citation_id:03d}",
        doc_id="int_internal_security_escalation_matrix",
        title="Internal Security Escalation Matrix",
        source="internal/internal_security_escalation_matrix.pdf",
        source_url=None,
        section="8. Example Employee Instructions",
        page_start=5,
        page_end=6,
        topic="security_escalation",
        confidentiality="Internal",
        authority_rank=1,
    )
