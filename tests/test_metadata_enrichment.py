from src.ingestion.metadata_enrichment import (
    build_enrichment_report,
    enrich_chunk,
    enrich_chunks,
)


def test_metadata_enrichment_assigns_representative_subtopics() -> None:
    cases = [
        (_chunk("security_escalation", "What to do after a phishing clicked link"), "phishing_clicked_link"),
        (_chunk("security_escalation", "Employee laptop stolen while travelling"), "lost_stolen_laptop"),
        (_chunk("software_request", "Request non-standard software with manager approval"), "non_standard_software"),
        (_chunk("access_request", "Admin production access requires security review"), "security_review"),
        (_chunk("it_service_catalog", "P1 and P2 priority incidents are escalated"), "p1_p2_priority"),
        (_chunk("data_classification", "Confidential data handling guidelines"), "confidential_data"),
        (_chunk("mfa_authentication", "Lost MFA device reset workflow"), "lost_authenticator"),
    ]

    for chunk, expected_subtopic in cases:
        assert enrich_chunk(chunk)["subtopic"] == expected_subtopic


def test_metadata_enrichment_assigns_chunk_type() -> None:
    cases = [
        (_chunk("phishing", "Table of Contents 1 Introduction", section="Table of Contents"), "table_of_contents"),
        (_chunk("phishing", "Additional resources https://a.test https://b.test https://c.test", section="Resources"), "resource_list"),
        (_chunk("phishing", "Revision history and publication history"), "version_history"),
        (_chunk("access_request", "Submit the request, get approval, and notify the owner."), "procedure"),
    ]

    for chunk, expected_chunk_type in cases:
        assert enrich_chunk(chunk)["chunk_type"] == expected_chunk_type


def test_metadata_enrichment_preserves_identity_fields() -> None:
    chunk = _chunk("access_request", "Submit a production access request.")

    enriched = enrich_chunk(chunk)

    for field in ("chunk_id", "text", "content_hash", "page_start", "page_end"):
        assert enriched[field] == chunk[field]


def test_metadata_enrichment_report_counts_null_subtopics() -> None:
    before = [
        _chunk("phishing", "Report phishing.", subtopic=None),
        _chunk("access_request", "Request access.", subtopic="request_workflow"),
    ]
    after = enrich_chunks(before)

    report = build_enrichment_report(before, after, backup_path="backup.jsonl")  # type: ignore[arg-type]

    assert report["total_chunks"] == 2
    assert report["subtopic_null_before"] == 1
    assert report["subtopic_null_after"] == 0
    assert report["changed_chunks_count"] >= 1


def _chunk(
    topic: str,
    text: str,
    section: str = "Useful Section",
    subtopic: str | None = None,
) -> dict:
    return {
        "chunk_id": f"{topic}__chunk001",
        "doc_id": f"doc_{topic}",
        "source": "internal/example.pdf",
        "source_url": None,
        "title": "Example",
        "section": section,
        "section_path": ["Example", section],
        "page_start": 1,
        "page_end": 1,
        "business_domain": "enterprise_it_security",
        "topic": topic,
        "subtopic": subtopic,
        "department": "Security Operations",
        "audience": "Enterprise IT and Security Teams",
        "confidentiality": "Internal",
        "document_type": "procedure",
        "source_type": "internal_pdf",
        "authority_rank": 1,
        "version": "unknown",
        "effective_date": "unknown",
        "language": "en",
        "content_hash": "abc123",
        "ingested_at": "2026-07-07T12:32:40Z",
        "text": text,
    }
