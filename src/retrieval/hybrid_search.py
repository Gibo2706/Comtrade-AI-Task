from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from src.config import get_env_bool, get_env_int, load_environment
from src.observability.timing import StageTimer
from src.retrieval.lexical_search import run_lexical_search_with_diagnostics
from src.retrieval.models import SearchFilters, SearchResult, SemanticSearchDiagnostics, SemanticSearchRun
from src.retrieval.post_ranker import post_rank_results
from src.retrieval.query_intent import classify_query
from src.retrieval.semantic_search import format_search_results, run_semantic_search_with_diagnostics


VectorSearchFn = Callable[[str, int, SearchFilters, int, bool], SemanticSearchRun]
LexicalSearchFn = Callable[[str, int, SearchFilters], SemanticSearchRun]


def run_hybrid_search(
    query: str,
    top_k: int,
    filters: SearchFilters,
    vector_top_k: int = 30,
    lexical_top_k: int = 30,
    rrf_k: int = 60,
    enable_lexical: bool = True,
    use_post_ranking: bool = True,
) -> list[SearchResult]:
    return run_hybrid_search_with_diagnostics(
        query=query,
        top_k=top_k,
        filters=filters,
        vector_top_k=vector_top_k,
        lexical_top_k=lexical_top_k,
        rrf_k=rrf_k,
        enable_lexical=enable_lexical,
        use_post_ranking=use_post_ranking,
    ).results


def run_hybrid_search_with_diagnostics(
    query: str,
    top_k: int,
    filters: SearchFilters,
    vector_top_k: int = 30,
    lexical_top_k: int = 30,
    rrf_k: int = 60,
    enable_lexical: bool = True,
    use_post_ranking: bool = True,
    vector_search_fn: VectorSearchFn = run_semantic_search_with_diagnostics,
    lexical_search_fn: LexicalSearchFn = run_lexical_search_with_diagnostics,
) -> SemanticSearchRun:
    if not query.strip():
        raise ValueError("Search query cannot be empty")
    if top_k <= 0:
        raise ValueError("top_k must be positive")
    if vector_top_k <= 0:
        raise ValueError("vector_top_k must be positive")
    if lexical_top_k <= 0:
        raise ValueError("lexical_top_k must be positive")
    if rrf_k <= 0:
        raise ValueError("rrf_k must be positive")

    timer = StageTimer()
    vector_error: Exception | None = None
    try:
        with timer.stage("hybrid_vector_ms"):
            vector_run = vector_search_fn(query, vector_top_k, filters, vector_top_k, False)
    except Exception as exc:
        if not enable_lexical or not get_env_bool("HYBRID_DEGRADE_TO_LEXICAL", True):
            raise
        vector_error = exc
        vector_run = SemanticSearchRun(results=[])

    lexical_run = SemanticSearchRun(results=[])
    if enable_lexical:
        with timer.stage("hybrid_lexical_ms"):
            lexical_run = lexical_search_fn(query, lexical_top_k, filters)
    else:
        timer.set("hybrid_lexical_ms", 0)

    with timer.stage("rrf_fusion_ms"):
        fused_results = reciprocal_rank_fusion(
            vector_results=vector_run.results,
            lexical_results=lexical_run.results,
            rrf_k=rrf_k,
        )

    if use_post_ranking:
        with timer.stage("post_ranking_ms"):
            ranked_results = post_rank_results(query, classify_query(query), fused_results)[:top_k]
    else:
        timer.set("post_ranking_ms", 0)
        ranked_results = fused_results[:top_k]

    timing = _hybrid_timing(timer, vector_run, lexical_run)
    return SemanticSearchRun(
        results=ranked_results,
        diagnostics=SemanticSearchDiagnostics(
            timing=timing,
            query_embedding_cache=dict(vector_run.diagnostics.query_embedding_cache),
            metadata={
                **dict(lexical_run.diagnostics.metadata),
                "retrieval_mode": "hybrid",
                "vector_candidate_count": len(vector_run.results),
                "lexical_candidate_count": len(lexical_run.results),
                "rrf_k": rrf_k,
                "hybrid_enable_lexical": enable_lexical,
                "vector_degraded_to_lexical": vector_error is not None,
                "vector_error_type": (
                    vector_error.__class__.__name__ if vector_error is not None else None
                ),
            },
        ),
    )


def reciprocal_rank_fusion(
    vector_results: list[SearchResult],
    lexical_results: list[SearchResult],
    rrf_k: int = 60,
) -> list[SearchResult]:
    fused: dict[str, dict[str, Any]] = {}

    _add_ranked_results(fused, vector_results, "vector", rrf_k)
    _add_ranked_results(fused, lexical_results, "lexical", rrf_k)

    ordered = sorted(
        fused.values(),
        key=lambda item: (
            item["rrf_score"],
            item.get("vector_score") or 0.0,
            item.get("lexical_score") or 0.0,
            str(item["payload"].get("chunk_id") or ""),
        ),
        reverse=True,
    )
    top_rrf_score = max((item["rrf_score"] for item in ordered), default=1.0) or 1.0

    results: list[SearchResult] = []
    for rank, item in enumerate(ordered, start=1):
        sources = tuple(source for source in ("vector", "lexical") if source in item["sources"])
        rrf_score = float(item["rrf_score"])
        reasons = ["rrf_fusion", *[f"{source}_candidate" for source in sources]]
        results.append(
            SearchResult(
                rank=rank,
                score=round(rrf_score / top_rrf_score, 6),
                payload=dict(item["payload"]),
                adjusted_score=None,
                ranking_reasons=tuple(reasons),
                candidate_rank=rank,
                retrieval_source="hybrid",
                retrieval_sources=sources,
                vector_score=item.get("vector_score"),
                lexical_score=item.get("lexical_score"),
                rrf_score=round(rrf_score, 8),
            )
        )
    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run hybrid vector + lexical retrieval with RRF.")
    parser.add_argument("query", help="Natural-language search query")
    parser.add_argument("--top-k", type=int, default=get_env_int("TOP_K", 8))
    parser.add_argument("--vector-top-k", type=int, default=get_env_int("HYBRID_VECTOR_TOP_K", 30))
    parser.add_argument("--lexical-top-k", type=int, default=get_env_int("HYBRID_LEXICAL_TOP_K", 30))
    parser.add_argument("--rrf-k", type=int, default=get_env_int("HYBRID_RRF_K", 60))
    parser.add_argument("--no-lexical", action="store_true")
    parser.add_argument("--no-post-ranking", action="store_true")
    parser.add_argument("--debug-ranking", action="store_true")
    parser.add_argument("--topic")
    parser.add_argument("--subtopic")
    parser.add_argument("--department")
    parser.add_argument("--confidentiality")
    parser.add_argument("--source-type", action="append", default=[])
    parser.add_argument("--authority-rank-lte", type=int)
    return parser


def main() -> None:
    load_environment()
    parser = build_parser()
    args = parser.parse_args()
    filters = SearchFilters(
        topic=args.topic,
        subtopic=args.subtopic,
        department=args.department,
        confidentiality=args.confidentiality,
        source_types=tuple(args.source_type),
        authority_rank_lte=args.authority_rank_lte,
    )

    try:
        search_run = run_hybrid_search_with_diagnostics(
            query=args.query,
            top_k=args.top_k,
            filters=filters,
            vector_top_k=args.vector_top_k,
            lexical_top_k=args.lexical_top_k,
            rrf_k=args.rrf_k,
            enable_lexical=not args.no_lexical,
            use_post_ranking=not args.no_post_ranking,
        )
    except Exception as exc:
        print(f"Hybrid search failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    print(
        format_search_results(
            search_run.results,
            use_post_ranking=not args.no_post_ranking,
            debug_ranking=args.debug_ranking,
            timing=search_run.diagnostics.timing,
            query_embedding_cache=search_run.diagnostics.query_embedding_cache,
        )
    )


def _add_ranked_results(
    fused: dict[str, dict[str, Any]],
    results: list[SearchResult],
    source: str,
    rrf_k: int,
) -> None:
    for fallback_rank, result in enumerate(results, start=1):
        chunk_id = str(result.payload.get("chunk_id") or "")
        if not chunk_id:
            continue
        rank = result.rank or fallback_rank
        entry = fused.setdefault(
            chunk_id,
            {
                "payload": dict(result.payload),
                "sources": set(),
                "rrf_score": 0.0,
                "vector_score": None,
                "lexical_score": None,
            },
        )
        entry["rrf_score"] += 1.0 / (rrf_k + rank)
        entry["sources"].add(source)
        if source == "vector":
            entry["vector_score"] = result.vector_score if result.vector_score is not None else result.score
            if entry.get("payload_source") != "vector":
                entry["payload"] = dict(result.payload)
                entry["payload_source"] = "vector"
        elif source == "lexical":
            entry["lexical_score"] = result.lexical_score if result.lexical_score is not None else result.score
            if "payload_source" not in entry:
                entry["payload"] = dict(result.payload)
                entry["payload_source"] = "lexical"


def _hybrid_timing(
    timer: StageTimer,
    vector_run: SemanticSearchRun,
    lexical_run: SemanticSearchRun,
) -> dict[str, int]:
    vector_timing = dict(vector_run.diagnostics.timing)
    lexical_timing = dict(lexical_run.diagnostics.timing)
    timing = {
        "embedding_ms": vector_timing.get("embedding_ms", 0),
        "qdrant_search_ms": vector_timing.get("qdrant_search_ms", 0),
        "lexical_index_ms": lexical_timing.get("lexical_index_ms", 0),
        "lexical_search_ms": lexical_timing.get("lexical_search_ms", 0),
        "lexical_ms": lexical_timing.get(
            "total_ms",
            lexical_timing.get("lexical_index_ms", 0) + lexical_timing.get("lexical_search_ms", 0),
        ),
        "rrf_fusion_ms": 0,
        "post_ranking_ms": 0,
        "hybrid_ms": 0,
        "hybrid_total_ms": 0,
        "total_ms": 0,
    }
    timer_values = timer.to_dict(include_total=True)
    timing.update(timer_values)
    timing["hybrid_ms"] = timer_values.get("total_ms", 0)
    timing["hybrid_total_ms"] = timer_values.get("total_ms", 0)
    return timing


def _lexical_enabled_default() -> bool:
    return get_env_bool("HYBRID_ENABLE_LEXICAL", True)


if __name__ == "__main__":
    main()
