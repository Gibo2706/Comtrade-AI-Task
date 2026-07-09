from src.ingestion.chunker import chunk_document
from src.ingestion.models import DocumentMetadata, PageText


def _document() -> DocumentMetadata:
    return DocumentMetadata(
        doc_id="internal_security_escalation_matrix",
        title="Internal Security Escalation Matrix",
        filename="internal/internal_security_escalation_matrix.pdf",
        source_type="synthetic_internal",
        source_url="local://data/raw/internal/internal_security_escalation_matrix.md",
        business_domain="enterprise_it_security",
        topic="security_escalation",
        department="Security Operations",
        confidentiality="Internal",
        document_type="procedure",
        language="English",
        expected_use="Test document",
    )


def test_chunking_does_not_produce_empty_chunks() -> None:
    pages = [
        PageText(
            doc_id="internal_security_escalation_matrix",
            page_number=1,
            raw_text="",
            cleaned_text=("1. Purpose\n\nThis is a useful paragraph about MFA, VPN, P1, P2, and incident response. " * 40),
            section="1. Purpose",
            section_path=["Internal Security Escalation Matrix", "1. Purpose"],
        ),
        PageText(
            doc_id="internal_security_escalation_matrix",
            page_number=2,
            raw_text="",
            cleaned_text=("2. Procedure\n\nEmployees report phishing and credential compromise quickly. " * 40),
            section="2. Procedure",
            section_path=["Internal Security Escalation Matrix", "2. Procedure"],
        ),
    ]

    chunks = chunk_document(_document(), pages, "2026-07-07T10:00:00Z")

    assert chunks
    assert all(chunk.text.strip() for chunk in chunks)


def test_chunk_ids_are_deterministic() -> None:
    pages = [
        PageText(
            doc_id="internal_security_escalation_matrix",
            page_number=3,
            raw_text="",
            cleaned_text=("3. Escalation Matrix\n\nSecurity escalation content. " * 80),
            section="3. Escalation Matrix",
            section_path=["Internal Security Escalation Matrix", "3. Escalation Matrix"],
        )
    ]

    first = chunk_document(_document(), pages, "2026-07-07T10:00:00Z")
    second = chunk_document(_document(), pages, "2026-07-07T10:00:00Z")

    assert [chunk.chunk_id for chunk in first] == [chunk.chunk_id for chunk in second]
    assert first[0].chunk_id == "internal_security_escalation_matrix__p003__chunk001"


def test_page_start_and_page_end_are_valid() -> None:
    pages = [
        PageText(
            doc_id="internal_security_escalation_matrix",
            page_number=1,
            raw_text="",
            cleaned_text=("1. Purpose\n\nSecurity content. " * 50),
            section="1. Purpose",
            section_path=["Internal Security Escalation Matrix", "1. Purpose"],
        ),
        PageText(
            doc_id="internal_security_escalation_matrix",
            page_number=2,
            raw_text="",
            cleaned_text=("2. Scope\n\nMore security content. " * 50),
            section="2. Scope",
            section_path=["Internal Security Escalation Matrix", "2. Scope"],
        ),
    ]

    chunks = chunk_document(_document(), pages, "2026-07-07T10:00:00Z")

    assert all(chunk.page_start >= 1 for chunk in chunks)
    assert all(chunk.page_start <= chunk.page_end for chunk in chunks)
