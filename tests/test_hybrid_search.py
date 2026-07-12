from src.retrieval.hybrid_search import reciprocal_rank_fusion, run_hybrid_search_with_diagnostics
from src.retrieval.models import SearchFilters, SearchResult, SemanticSearchDiagnostics, SemanticSearchRun


def test_rrf_combines_vector_and_lexical_rankings() -> None:
    fused = reciprocal_rank_fusion(
        vector_results=[
            _result("a", rank=1, score=0.9, source="vector"),
            _result("b", rank=2, score=0.8, source="vector"),
        ],
        lexical_results=[
            _result("b", rank=1, score=1.0, source="lexical", lexical_score=4.0),
            _result("c", rank=2, score=0.7, source="lexical", lexical_score=2.0),
        ],
        rrf_k=60,
    )

    by_id = {result.payload["chunk_id"]: result for result in fused}
    assert by_id["b"].retrieval_sources == ("vector", "lexical")
    assert by_id["b"].rrf_score is not None
    assert fused[0].payload["chunk_id"] == "b"


def test_hybrid_preserves_vector_score_and_lexical_score() -> None:
    fused = reciprocal_rank_fusion(
        vector_results=[_result("same", rank=1, score=0.87, source="vector")],
        lexical_results=[_result("same", rank=1, score=1.0, source="lexical", lexical_score=3.5)],
    )

    result = fused[0]
    assert result.vector_score == 0.87
    assert result.lexical_score == 3.5
    assert result.rrf_score is not None


def test_hybrid_passes_metadata_filters_to_both_retrievers() -> None:
    seen_filters: list[SearchFilters] = []

    def vector_fn(
        query: str,
        top_k: int,
        filters: SearchFilters,
        candidate_k: int,
        use_post_ranking: bool,
    ) -> SemanticSearchRun:
        seen_filters.append(filters)
        return SemanticSearchRun(results=[_result("vector", rank=1, score=0.8, source="vector")])

    def lexical_fn(query: str, top_k: int, filters: SearchFilters) -> SemanticSearchRun:
        seen_filters.append(filters)
        return SemanticSearchRun(
            results=[_result("lexical", rank=1, score=1.0, source="lexical", lexical_score=4.0)]
        )

    filters = SearchFilters(
        topic="security_escalation",
        subtopic="lost_stolen_laptop",
        confidentiality="Internal",
        source_types=("synthetic_internal",),
        authority_rank_lte=1,
    )
    run_hybrid_search_with_diagnostics(
        "lost laptop",
        top_k=2,
        filters=filters,
        use_post_ranking=False,
        vector_search_fn=vector_fn,
        lexical_search_fn=lexical_fn,
    )

    assert seen_filters == [filters, filters]


def test_hybrid_can_prefer_keyword_critical_lexical_chunk_vector_missed() -> None:
    def vector_fn(
        query: str,
        top_k: int,
        filters: SearchFilters,
        candidate_k: int,
        use_post_ranking: bool,
    ) -> SemanticSearchRun:
        return SemanticSearchRun(results=[_result("semantic-only", rank=5, score=0.7, source="vector")])

    def lexical_fn(query: str, top_k: int, filters: SearchFilters) -> SemanticSearchRun:
        return SemanticSearchRun(
            results=[_result("p1-keyword", rank=1, score=1.0, source="lexical", lexical_score=5.0)]
        )

    run = run_hybrid_search_with_diagnostics(
        "P1 incident",
        top_k=2,
        filters=SearchFilters(),
        use_post_ranking=False,
        vector_search_fn=vector_fn,
        lexical_search_fn=lexical_fn,
    )

    assert run.results[0].payload["chunk_id"] == "p1-keyword"
    assert run.diagnostics.metadata["retrieval_mode"] == "hybrid"


def test_hybrid_degrades_to_lexical_when_vector_search_times_out(
    monkeypatch,
) -> None:
    monkeypatch.setenv("HYBRID_DEGRADE_TO_LEXICAL", "true")

    def vector_fn(*args, **kwargs) -> SemanticSearchRun:
        raise TimeoutError("embedding deadline exceeded")

    def lexical_fn(query: str, top_k: int, filters: SearchFilters) -> SemanticSearchRun:
        return SemanticSearchRun(
            results=[
                _result(
                    "lexical-fallback",
                    rank=1,
                    score=1.0,
                    source="lexical",
                    lexical_score=5.0,
                )
            ]
        )

    run = run_hybrid_search_with_diagnostics(
        "P1 incident",
        top_k=1,
        filters=SearchFilters(),
        use_post_ranking=False,
        vector_search_fn=vector_fn,
        lexical_search_fn=lexical_fn,
    )

    assert run.results[0].payload["chunk_id"] == "lexical-fallback"
    assert run.diagnostics.metadata["vector_degraded_to_lexical"] is True
    assert run.diagnostics.metadata["vector_error_type"] == "TimeoutError"


def _result(
    chunk_id: str,
    *,
    rank: int,
    score: float,
    source: str,
    lexical_score: float | None = None,
) -> SearchResult:
    return SearchResult(
        rank=rank,
        score=score,
        payload={
            "chunk_id": chunk_id,
            "doc_id": f"doc-{chunk_id}",
            "title": "Internal IT Service Catalog",
            "source": "internal/catalog.pdf",
            "section": "Priorities",
            "topic": "service_desk_sla",
            "subtopic": "priority",
            "text": "P1 and P2 incidents are handled by service desk priority.",
            "authority_rank": 1,
        },
        candidate_rank=rank,
        retrieval_source=source,
        retrieval_sources=(source,),
        vector_score=score if source == "vector" else None,
        lexical_score=lexical_score,
    )
