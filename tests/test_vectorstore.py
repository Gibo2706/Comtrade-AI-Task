from uuid import UUID

from src.vectorstore.qdrant_store import build_payload, deterministic_point_id


def test_qdrant_point_id_generation_is_deterministic() -> None:
    first = deterministic_point_id("pub_cisa_phishing__p001__chunk001")
    second = deterministic_point_id("pub_cisa_phishing__p001__chunk001")
    different = deterministic_point_id("pub_cisa_phishing__p001__chunk002")

    assert first == second
    assert first != different
    assert str(UUID(first)) == first


def test_payload_builder_preserves_citation_metadata() -> None:
    payload = build_payload(
        {
            "chunk_id": "chunk-1",
            "doc_id": "doc-1",
            "source": "public/example.pdf",
            "source_url": "https://example.test/source.pdf",
            "title": "Example Policy",
            "section": "Incident Reporting",
            "section_path": ["Example Policy", "Incident Reporting"],
            "page_start": 4,
            "page_end": 5,
            "business_domain": "enterprise_it_security",
            "topic": "phishing",
            "subtopic": "reporting",
            "chunk_type": "procedure",
            "retrieval_priority": "high",
            "department": "Security Operations",
            "confidentiality": "Public",
            "document_type": "guidance",
            "source_type": "public_pdf",
            "authority_rank": 2,
            "content_hash": "abc123",
            "ingested_at": "2026-07-07T12:32:40Z",
            "text": "Report suspicious messages to the security team.",
        }
    )

    assert payload["chunk_id"] == "chunk-1"
    assert payload["doc_id"] == "doc-1"
    assert payload["source"] == "public/example.pdf"
    assert payload["title"] == "Example Policy"
    assert payload["section"] == "Incident Reporting"
    assert payload["page_start"] == 4
    assert payload["page_end"] == 5
    assert payload["text"].startswith("Report suspicious")
    assert payload["subtopic"] == "reporting"
    assert payload["chunk_type"] == "procedure"
    assert payload["retrieval_priority"] == "high"
