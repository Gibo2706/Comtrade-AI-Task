from src.ingestion.chunker import chunk_document
from src.ingestion.models import CHUNK_REQUIRED_FIELDS, DocumentMetadata, PageText


def test_chunk_metadata_contains_required_fields() -> None:
    document = DocumentMetadata(
        doc_id="cisa_phishing_guidance",
        title="CISA Phishing Guidance",
        filename="public/cisa_phishing_guidance.pdf",
        source_type="public",
        source_url="https://www.cisa.gov/example.pdf",
        business_domain="enterprise_it_security",
        topic="phishing",
        department="Security Awareness",
        confidentiality="Public",
        document_type="guidance",
        language="English",
        expected_use="Test document",
    )
    pages = [
        PageText(
            doc_id="cisa_phishing_guidance",
            page_number=4,
            raw_text="",
            cleaned_text=("4. Reporting\n\nReport phishing messages and suspicious MFA prompts. " * 60),
            section="4. Reporting",
            section_path=["CISA Phishing Guidance", "4. Reporting"],
        )
    ]

    chunk = chunk_document(document, pages, "2026-07-07T10:00:00Z")[0]
    payload = chunk.to_dict()

    assert all(payload.get(field) not in (None, "") for field in CHUNK_REQUIRED_FIELDS)
    assert chunk.authority_rank == 2
    assert chunk.source_type == "public_pdf"
    assert chunk.content_hash
