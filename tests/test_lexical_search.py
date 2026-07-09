from src.retrieval.lexical_search import LexicalSearchIndex, tokenize
from src.retrieval.models import SearchFilters


def test_tokenize_preserves_important_short_technical_tokens() -> None:
    tokens = tokenize("MFA VPN P1 P2 SEV2 admin access software laptop phishing")

    assert {"mfa", "vpn", "p1", "p2", "sev2"}.issubset(tokens)


def test_lexical_retriever_finds_exact_keyword_document() -> None:
    index = LexicalSearchIndex.from_payloads(
        [
            _chunk("weak", "General IT help and routine onboarding."),
            _chunk("strong", "Report phishing immediately and reset MFA credentials."),
        ]
    )

    results = index.search("phishing MFA", top_k=2, filters=SearchFilters())

    assert results[0].payload["chunk_id"] == "strong"
    assert results[0].retrieval_source == "lexical"
    assert results[0].lexical_score is not None


def test_bm25_ranks_exact_phrase_higher_than_weak_match() -> None:
    index = LexicalSearchIndex.from_payloads(
        [
            _chunk("phrase", "Production admin access requires Security approval."),
            _chunk("weak", "Production systems and admin tasks both exist. Access is reviewed."),
        ]
    )

    results = index.search("production admin access", top_k=2, filters=SearchFilters())

    assert results[0].payload["chunk_id"] == "phrase"
    assert "exact_phrase_boost" in results[0].ranking_reasons


def test_lexical_metadata_filters_apply() -> None:
    index = LexicalSearchIndex.from_payloads(
        [
            _chunk(
                "security",
                "Lost laptop procedure.",
                topic="security_escalation",
                subtopic="lost_stolen_laptop",
                source_type="synthetic_internal",
                confidentiality="Internal",
                authority_rank=1,
            ),
            _chunk(
                "public",
                "Lost laptop public reference.",
                topic="security_escalation",
                subtopic="lost_stolen_laptop",
                source_type="public_pdf",
                confidentiality="Public",
                authority_rank=2,
            ),
        ]
    )

    results = index.search(
        "lost laptop",
        top_k=5,
        filters=SearchFilters(
            topic="security_escalation",
            subtopic="lost_stolen_laptop",
            confidentiality="Internal",
            source_types=("synthetic_internal",),
            authority_rank_lte=1,
        ),
    )

    assert [result.payload["chunk_id"] for result in results] == ["security"]


def _chunk(
    chunk_id: str,
    text: str,
    *,
    topic: str = "security_escalation",
    subtopic: str = "phishing",
    source_type: str = "synthetic_internal",
    confidentiality: str = "Internal",
    authority_rank: int = 1,
) -> dict:
    return {
        "chunk_id": chunk_id,
        "doc_id": f"doc-{chunk_id}",
        "title": "Internal Security Escalation Matrix",
        "source": "internal/security.pdf",
        "source_type": source_type,
        "section": "Procedure",
        "topic": topic,
        "subtopic": subtopic,
        "confidentiality": confidentiality,
        "authority_rank": authority_rank,
        "retrieval_priority": "high",
        "text": text,
    }
