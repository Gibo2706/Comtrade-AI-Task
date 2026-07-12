from __future__ import annotations

import argparse
import re
import sys
from typing import Any

from src.config import (
    get_env_float,
    get_env_int,
    get_env_str,
    load_environment,
    require_openai_embedding_provider,
)
from src.embeddings.openai_provider import OpenAIEmbeddingProvider
from src.observability.timing import StageTimer
from src.retrieval.post_ranker import post_rank_results
from src.retrieval.query_intent import classify_query
from src.retrieval.models import (
    SearchFilters,
    SearchResult,
    SemanticSearchDiagnostics,
    SemanticSearchRun,
)
from src.vectorstore.qdrant_store import QdrantVectorStore


def build_qdrant_filter(filters: SearchFilters) -> Any | None:
    conditions: list[Any] = []
    models = _qdrant_models()

    if filters.topic:
        conditions.append(_match_condition(models, "topic", filters.topic))
    if filters.subtopic:
        conditions.append(_match_condition(models, "subtopic", filters.subtopic))
    if filters.department:
        conditions.append(_match_condition(models, "department", filters.department))
    if filters.confidentiality:
        conditions.append(_match_condition(models, "confidentiality", filters.confidentiality))
    if filters.source_types:
        conditions.append(_source_type_condition(models, filters.source_types))
    if filters.authority_rank_lte is not None:
        conditions.append(
            models.FieldCondition(
                key="authority_rank",
                range=models.Range(lte=filters.authority_rank_lte),
            )
        )

    if not conditions:
        return None
    return models.Filter(must=conditions)


def run_semantic_search(
    query: str,
    top_k: int,
    filters: SearchFilters,
    candidate_k: int = 30,
    use_post_ranking: bool = True,
) -> list[SearchResult]:
    return run_semantic_search_with_diagnostics(
        query=query,
        top_k=top_k,
        filters=filters,
        candidate_k=candidate_k,
        use_post_ranking=use_post_ranking,
    ).results


def run_semantic_search_with_diagnostics(
    query: str,
    top_k: int,
    filters: SearchFilters,
    candidate_k: int = 30,
    use_post_ranking: bool = True,
) -> SemanticSearchRun:
    if not query.strip():
        raise ValueError("Search query cannot be empty")
    if top_k <= 0:
        raise ValueError("top_k must be positive")
    if candidate_k <= 0:
        raise ValueError("candidate_k must be positive")

    timer = StageTimer()
    require_openai_embedding_provider()
    provider = OpenAIEmbeddingProvider()
    store = QdrantVectorStore(
        qdrant_url=get_env_str("QDRANT_URL", "http://localhost:6333"),
        collection_name=get_env_str("QDRANT_COLLECTION", "enterprise_knowledge"),
        timeout_seconds=get_env_float("QDRANT_TIMEOUT_SECONDS", 1.5),
    )
    with timer.stage("embedding_ms"):
        query_vector = provider.embed_query(query)
    qdrant_filter = build_qdrant_filter(filters)
    requested_candidates = max(top_k, candidate_k if use_post_ranking else top_k)
    with timer.stage("qdrant_search_ms"):
        points = store.search(
            query_vector=query_vector,
            top_k=requested_candidates,
            query_filter=qdrant_filter,
        )
    candidate_results = [
        SearchResult.from_qdrant_point(rank=index, point=point)
        for index, point in enumerate(points, start=1)
    ]

    if not use_post_ranking:
        timer.set("post_ranking_ms", 0)
        return SemanticSearchRun(
            results=candidate_results[:top_k],
            diagnostics=SemanticSearchDiagnostics(
                timing=timer.to_dict(),
                query_embedding_cache=provider.last_query_cache_info.to_dict(),
            ),
        )

    with timer.stage("post_ranking_ms"):
        intent = classify_query(query)
        ranked_results = post_rank_results(query, intent, candidate_results)[:top_k]
    return SemanticSearchRun(
        results=ranked_results,
        diagnostics=SemanticSearchDiagnostics(
            timing=timer.to_dict(),
            query_embedding_cache=provider.last_query_cache_info.to_dict(),
        ),
    )


def format_search_results(
    results: list[SearchResult],
    use_post_ranking: bool = True,
    debug_ranking: bool = False,
    timing: dict[str, int] | None = None,
    query_embedding_cache: dict[str, Any] | None = None,
) -> str:
    blocks: list[str] = []
    if debug_ranking:
        blocks.extend(_format_search_debug(timing, query_embedding_cache))
        if blocks:
            blocks.append("")

    if not results:
        blocks.append("No matching chunks found.")
        return "\n".join(blocks).rstrip()

    for result in results:
        payload = result.payload
        page_range = _page_range(payload.get("page_start"), payload.get("page_end"))
        lines = [f"Result {result.rank}"]
        if use_post_ranking:
            lines.append(f"  adjusted_score: {_score(result.adjusted_score)}")
            lines.append(f"  score: {result.score:.4f}")
            lines.append(f"  retrieval_sources: {_reasons(result.retrieval_sources)}")
            if result.vector_score is not None:
                lines.append(f"  vector_score: {result.vector_score:.4f}")
            if result.lexical_score is not None:
                lines.append(f"  lexical_score: {result.lexical_score:.4f}")
            if result.rrf_score is not None:
                lines.append(f"  rrf_score: {result.rrf_score:.6f}")
            if debug_ranking:
                lines.append(f"  candidate_rank: {_value(result.candidate_rank)}")
                lines.append(f"  reasons: {_reasons(result.ranking_reasons)}")
                lines.append(f"  adjustments: {_adjustments(result.ranking_adjustments)}")
        else:
            lines.append(f"  score: {result.score:.4f}")
        lines.extend(
            [
                f"  chunk_id: {_value(payload.get('chunk_id'))}",
                f"  doc_id: {_value(payload.get('doc_id'))}",
                f"  title: {_value(payload.get('title'))}",
                f"  source: {_value(payload.get('source'))}",
                f"  section: {_value(payload.get('section'))}",
                f"  pages: {page_range}",
                f"  topic: {_value(payload.get('topic'))}",
                f"  confidentiality: {_value(payload.get('confidentiality'))}",
                f"  authority_rank: {_value(payload.get('authority_rank'))}",
                "  text_preview:",
                f"    {_preview(str(payload.get('text') or ''))}",
                "",
            ]
        )
        blocks.extend(lines)
    return "\n".join(blocks).rstrip()


def build_parser(default_top_k: int, default_candidate_k: int) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run semantic search against the Qdrant index.")
    parser.add_argument("query", help="Natural-language search query")
    parser.add_argument("--top-k", type=int, default=default_top_k)
    parser.add_argument("--candidate-k", type=int, default=default_candidate_k)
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
    parser = build_parser(
        default_top_k=get_env_int("TOP_K", 8),
        default_candidate_k=get_env_int("CANDIDATE_K", 30),
    )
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
        use_post_ranking = not args.no_post_ranking
        search_run = run_semantic_search_with_diagnostics(
            args.query,
            top_k=args.top_k,
            filters=filters,
            candidate_k=args.candidate_k,
            use_post_ranking=use_post_ranking,
        )
    except Exception as exc:
        print(f"Semantic search failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    print(
        format_search_results(
            search_run.results,
            use_post_ranking=use_post_ranking,
            debug_ranking=args.debug_ranking,
            timing=search_run.diagnostics.timing,
            query_embedding_cache=search_run.diagnostics.query_embedding_cache,
        )
    )


def _qdrant_models() -> Any:
    try:
        from qdrant_client import models
    except ImportError as exc:
        raise RuntimeError(
            "The qdrant-client package is required. Install dependencies with "
            "`python -m pip install -r requirements.txt`."
        ) from exc
    return models


def _match_condition(models: Any, key: str, value: str) -> Any:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))


def _source_type_condition(models: Any, source_types: tuple[str, ...]) -> Any:
    if len(source_types) == 1:
        return _match_condition(models, "source_type", source_types[0])
    return models.FieldCondition(
        key="source_type",
        match=models.MatchAny(any=list(source_types)),
    )


def _page_range(page_start: Any, page_end: Any) -> str:
    if page_start in (None, "") and page_end in (None, ""):
        return "unknown"
    if page_start == page_end:
        return str(page_start)
    return f"{_value(page_start)}-{_value(page_end)}"


def _preview(text: str, length: int = 500) -> str:
    normalized = re.sub(r"\s+", " ", text).strip()
    if len(normalized) <= length:
        return normalized
    return normalized[: length - 3].rstrip() + "..."


def _value(value: Any) -> str:
    if value in (None, ""):
        return "unknown"
    return str(value)


def _score(value: float | None) -> str:
    if value is None:
        return "unknown"
    return f"{value:.4f}"


def _reasons(reasons: tuple[str, ...]) -> str:
    return ", ".join(reasons) if reasons else "none"


def _adjustments(adjustments: dict[str, float]) -> str:
    if not adjustments:
        return "none"
    return ", ".join(f"{name}={value:+.3f}" for name, value in adjustments.items())


def _format_search_debug(
    timing: dict[str, int] | None,
    query_embedding_cache: dict[str, Any] | None,
) -> list[str]:
    lines: list[str] = []
    cache_info = query_embedding_cache or {}
    if cache_info:
        lines.extend(
            [
                f"query_embedding_cache_hit: {cache_info.get('hit')}",
                f"query_embedding_cache_path: {_value(cache_info.get('path'))}",
                f"query_embedding_cache_key: {_value(cache_info.get('query_hash'))}",
            ]
        )
        if cache_info.get("warning"):
            lines.append(f"query_embedding_cache_warning: {cache_info['warning']}")

    timing_values = timing or {}
    if timing_values:
        lines.append("Timing:")
        for key in ("embedding_ms", "qdrant_search_ms", "post_ranking_ms", "total_ms"):
            lines.append(f"{key}: {timing_values.get(key, 0)}")

    return lines


if __name__ == "__main__":
    main()
