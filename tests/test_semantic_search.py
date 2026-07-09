import pytest

from src.retrieval.models import SearchFilters
from src.retrieval.models import SearchResult
from src.retrieval.semantic_search import build_qdrant_filter, format_search_results


pytest.importorskip("qdrant_client")


def test_semantic_search_filter_builder_creates_qdrant_filter() -> None:
    qdrant_filter = build_qdrant_filter(
        SearchFilters(
            topic="phishing",
            department="Security Operations",
            confidentiality="Internal",
            source_types=("public_pdf", "internal_pdf"),
            authority_rank_lte=2,
        )
    )

    data = _model_to_dict(qdrant_filter)
    conditions = data["must"]
    keys = {condition["key"] for condition in conditions}

    assert keys == {
        "topic",
        "department",
        "confidentiality",
        "source_type",
        "authority_rank",
    }
    assert _condition_for(conditions, "topic")["match"]["value"] == "phishing"
    assert _condition_for(conditions, "source_type")["match"]["any"] == [
        "public_pdf",
        "internal_pdf",
    ]
    assert _condition_for(conditions, "authority_rank")["range"]["lte"] == 2


def test_semantic_search_debug_output_includes_timing_and_cache_info() -> None:
    output = format_search_results(
        [
            SearchResult(
                rank=1,
                score=0.80,
                adjusted_score=0.85,
                payload={
                    "chunk_id": "chunk-1",
                    "doc_id": "doc-1",
                    "title": "Title",
                    "source": "source.pdf",
                    "section": "Section",
                    "page_start": 1,
                    "page_end": 1,
                    "topic": "phishing",
                    "confidentiality": "Public",
                    "authority_rank": 2,
                    "text": "Useful context.",
                },
            )
        ],
        debug_ranking=True,
        timing={"embedding_ms": 10, "qdrant_search_ms": 2, "post_ranking_ms": 1, "total_ms": 13},
        query_embedding_cache={
            "hit": True,
            "path": "data/cache/query_embeddings.sqlite",
            "query_hash": "abc123",
        },
    )

    assert "query_embedding_cache_hit: True" in output
    assert "Timing:" in output
    assert "embedding_ms: 10" in output
    assert "qdrant_search_ms: 2" in output


def _model_to_dict(model: object) -> dict:
    if hasattr(model, "model_dump"):
        return model.model_dump(exclude_none=True)
    return model.dict(exclude_none=True)


def _condition_for(conditions: list[dict], key: str) -> dict:
    return next(condition for condition in conditions if condition["key"] == key)
