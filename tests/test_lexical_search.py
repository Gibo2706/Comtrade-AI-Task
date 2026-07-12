import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.retrieval.lexical_search import (
    LexicalSearchIndex,
    clear_lexical_index_cache,
    get_cached_lexical_index,
    run_lexical_search_with_diagnostics,
    tokenize,
)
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


def test_lexical_index_cache_build_hit_and_invalidation(tmp_path: Path) -> None:
    chunks_path = tmp_path / "chunks.jsonl"
    _write_chunks(chunks_path, [_chunk("one", "Report phishing immediately.")])
    clear_lexical_index_cache()

    first = run_lexical_search_with_diagnostics(
        "phishing", 3, SearchFilters(), chunks_path
    )
    second = run_lexical_search_with_diagnostics(
        "phishing", 3, SearchFilters(), chunks_path
    )
    _write_chunks(
        chunks_path,
        [
            _chunk("one", "Report phishing immediately."),
            _chunk("two", "Reset MFA after a credential incident."),
        ],
    )
    third = run_lexical_search_with_diagnostics("MFA", 3, SearchFilters(), chunks_path)

    assert first.diagnostics.metadata["lexical_index_cache"]["hit"] is False
    assert second.diagnostics.metadata["lexical_index_cache"]["hit"] is True
    assert [result.payload["chunk_id"] for result in first.results] == [
        result.payload["chunk_id"] for result in second.results
    ]
    assert [result.score for result in first.results] == [
        result.score for result in second.results
    ]
    assert third.diagnostics.metadata["lexical_index_cache"]["hit"] is False
    assert third.diagnostics.metadata["lexical_index_cache"]["invalidated"] is True
    assert third.diagnostics.metadata["lexical_index_cache"]["document_count"] == 2


def test_lexical_index_cache_separates_files(tmp_path: Path) -> None:
    first_path = tmp_path / "first.jsonl"
    second_path = tmp_path / "second.jsonl"
    _write_chunks(first_path, [_chunk("one", "phishing response")])
    _write_chunks(second_path, [_chunk("two", "software approval")])
    clear_lexical_index_cache()

    first, first_diagnostics = get_cached_lexical_index(first_path)
    second, second_diagnostics = get_cached_lexical_index(second_path)

    assert first is not second
    assert first_diagnostics["hit"] is False
    assert second_diagnostics["hit"] is False
    assert first.documents[0].payload["chunk_id"] == "one"
    assert second.documents[0].payload["chunk_id"] == "two"


def test_concurrent_first_access_builds_lexical_index_once(
    tmp_path: Path, monkeypatch
) -> None:
    chunks_path = tmp_path / "chunks.jsonl"
    _write_chunks(chunks_path, [_chunk("one", "phishing response")])
    clear_lexical_index_cache()
    original = LexicalSearchIndex.from_jsonl.__func__
    calls = 0
    calls_lock = threading.Lock()

    def counting_from_jsonl(cls, path: Path):
        nonlocal calls
        with calls_lock:
            calls += 1
        return original(cls, path)

    monkeypatch.setattr(
        LexicalSearchIndex, "from_jsonl", classmethod(counting_from_jsonl)
    )

    with ThreadPoolExecutor(max_workers=6) as executor:
        indexes = list(
            executor.map(
                lambda _: get_cached_lexical_index(chunks_path)[0],
                range(12),
            )
        )

    assert calls == 1
    assert all(index is indexes[0] for index in indexes)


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


def _write_chunks(path: Path, chunks: list[dict]) -> None:
    path.write_text(
        "".join(f"{json.dumps(chunk, sort_keys=True)}\n" for chunk in chunks),
        encoding="utf-8",
    )
