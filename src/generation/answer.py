from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable

from src.config import get_env_bool, get_env_float, get_env_int, get_env_str, load_environment
from src.generation.citations import (
    format_sources,
    select_citations_by_ids,
    validate_citation_markers,
)
from src.generation.context_builder import build_context
from src.generation.guardrails import (
    INSUFFICIENT_CONTEXT_ANSWER,
    check_post_generation_guardrails,
    check_pre_generation_guardrails,
)
from src.generation.answer_service import (
    AnswerGenerationError,
    build_messages as _service_build_messages,
    generate_answer as _service_generate_answer,
)
from src.generation.models import AnswerRunConfig, BuiltContext, Citation, GuardrailResult
from src.llm.base import LLMProvider, LLMResponse
from src.llm.openai_compatible_provider import OpenAICompatibleProvider
from src.observability.timing import StageTimer
from src.retrieval.models import SearchFilters, SearchResult, SemanticSearchRun
from src.retrieval.query_intent import classify_query
from src.retrieval.semantic_search import run_semantic_search_with_diagnostics


SearchFn = Callable[[str, int, SearchFilters, int, bool], list[SearchResult] | SemanticSearchRun]
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


def generate_answer(
    config: AnswerRunConfig,
    llm_provider: LLMProvider | None = None,
    search_fn: SearchFn = run_semantic_search_with_diagnostics,
) -> dict[str, Any]:
    return _service_generate_answer(config, llm_provider=llm_provider, search_fn=search_fn)


def build_messages(
    question: str,
    context_text: str,
    concise_answers: bool = False,
    max_procedure_steps: int = 7,
) -> list[dict[str, str]]:
    return _service_build_messages(
        question,
        context_text,
        concise_answers=concise_answers,
        max_procedure_steps=max_procedure_steps,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate a grounded RAG answer with citations.")
    parser.add_argument("question", help="Natural-language question to answer")
    parser.add_argument("--top-k", type=int, default=_default_top_k())
    parser.add_argument("--candidate-k", type=int, default=_default_candidate_k())
    parser.add_argument("--max-context-chars", type=int, default=get_env_int("RAG_CONTEXT_MAX_CHARS", 12000))
    parser.add_argument("--max-chunks", type=int, default=get_env_int("RAG_MAX_CHUNKS", 6))
    parser.add_argument("--show-context", action="store_true")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--json", action="store_true", dest="json_output")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--no-post-ranking", action="store_true")
    parser.add_argument("--temperature", type=float, default=get_env_float("LLM_TEMPERATURE", 0.1))
    parser.add_argument("--max-tokens", type=int, default=get_env_int("LLM_MAX_TOKENS", 700))
    parser.add_argument("--concise", dest="concise_answers", action="store_true")
    parser.add_argument("--no-concise", dest="concise_answers", action="store_false")
    parser.set_defaults(concise_answers=get_env_bool("RAG_CONCISE_ANSWERS", True))
    parser.add_argument("--max-procedure-steps", type=int, default=get_env_int("RAG_MAX_PROCEDURE_STEPS", 7))
    return parser


def main() -> None:
    load_environment()
    parser = build_parser()
    args = parser.parse_args()

    config = AnswerRunConfig(
        question=args.question,
        top_k=args.top_k,
        candidate_k=args.candidate_k,
        max_context_chars=args.max_context_chars,
        max_chunks=args.max_chunks,
        show_context=args.show_context,
        debug=args.debug,
        use_post_ranking=not args.no_post_ranking,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
        min_vector_score=get_env_float("RAG_MIN_VECTOR_SCORE", 0.25),
        min_adjusted_score=get_env_float("RAG_MIN_ADJUSTED_SCORE", 0.30),
        require_citations=get_env_bool("RAG_REQUIRE_CITATIONS", True),
        concise_answers=args.concise_answers,
        max_procedure_steps=args.max_procedure_steps,
    )

    try:
        result = generate_answer(config)
    except Exception as exc:
        print(f"RAG answer generation failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    if args.output:
        _write_output(args.output, result, include_debug=args.debug, include_context=args.show_context)

    emit_json = args.json_output or (args.output is not None and args.output.suffix == ".json")
    if emit_json:
        print(json.dumps(result, indent=2))
    else:
        print(format_human_output(result, include_debug=args.debug, include_context=args.show_context))


def format_human_output(
    result: dict[str, Any],
    include_debug: bool = False,
    include_context: bool = False,
) -> str:
    format_started = time.monotonic()
    lines = [
        "Question:",
        result["question"],
        "",
        "Answer:",
        result["answer"],
        "",
        format_sources(
            _citations_from_dicts(result["citations"]),
            empty_message=_empty_sources_message(result),
        ),
    ]

    if include_context:
        lines.extend(["", "Context sent to LLM:", result["retrieval"].get("context_text", "")])

    if "timing" in result:
        result["timing"]["output_formatting_ms"] = _elapsed_ms(format_started)
    if include_debug:
        lines.extend(["", "Debug:", _format_debug(result)])

    return "\n".join(lines).rstrip()


def format_markdown_output(
    result: dict[str, Any],
    include_debug: bool = False,
    include_context: bool = False,
) -> str:
    format_started = time.monotonic()
    lines = [
        f"# RAG Answer",
        "",
        "## Question",
        "",
        result["question"],
        "",
        "## Answer",
        "",
        result["answer"],
        "",
        "## Sources",
        "",
    ]
    sources = format_sources(
        _citations_from_dicts(result["citations"]),
        empty_message=_empty_sources_message(result),
    ).splitlines()[1:]
    lines.extend(sources or [_empty_sources_message(result)])

    if include_context:
        lines.extend(["", "## Context Sent To LLM", "", "```text", result["retrieval"].get("context_text", ""), "```"])
    if "timing" in result:
        result["timing"]["output_formatting_ms"] = _elapsed_ms(format_started)
    if include_debug:
        lines.extend(["", "## Debug", "", "```text", _format_debug(result), "```"])

    return "\n".join(lines).rstrip() + "\n"


def _result_dict(
    config: AnswerRunConfig,
    answer: str,
    citations: tuple[Citation, ...],
    used_citation_ids: tuple[int, ...],
    retrieved_results: list[SearchResult],
    context: BuiltContext,
    query_intent: dict[str, Any],
    guardrails: GuardrailResult,
    llm_metadata: dict[str, Any],
    latency_ms: int,
    timing: dict[str, int],
    query_embedding_cache: dict[str, Any],
) -> dict[str, Any]:
    context_citation_ids = tuple(citation.citation_id for citation in context.citations)
    used_citation_id_set = set(used_citation_ids)
    unused_context_citation_ids = tuple(
        citation_id
        for citation_id in context_citation_ids
        if citation_id not in used_citation_id_set
    )
    retrieval: dict[str, Any] = {
        "candidate_k": config.candidate_k,
        "top_k": config.top_k,
        "retrieved_candidate_count": len(retrieved_results),
        "selected_context_chunk_count": len(context.chunks),
        "selected_context_chunks": [chunk.to_debug_dict() for chunk in context.chunks],
        "query_intent": query_intent,
        "use_post_ranking": config.use_post_ranking,
    }
    if config.debug:
        retrieval["excluded_chunks"] = [chunk.to_dict() for chunk in context.excluded_chunks]
        retrieval["retrieved_chunks"] = [
            _search_result_to_debug_dict(result) for result in retrieved_results
        ]
    if config.show_context:
        retrieval["context_text"] = context.context_text

    return {
        "question": config.question,
        "answer": answer,
        "citations": [citation.to_dict() for citation in citations],
        "used_citation_ids": list(used_citation_ids),
        "unused_context_citation_ids": list(unused_context_citation_ids),
        "retrieval": retrieval,
        "llm": llm_metadata,
        "guardrails": guardrails.to_dict(),
        "timing": timing,
        "query_embedding_cache": query_embedding_cache,
        "latency_ms": latency_ms,
    }


def _unpack_search_output(
    search_output: list[SearchResult] | SemanticSearchRun,
) -> tuple[list[SearchResult], dict[str, int], dict[str, Any]]:
    if isinstance(search_output, SemanticSearchRun):
        return (
            search_output.results,
            dict(search_output.diagnostics.timing),
            dict(search_output.diagnostics.query_embedding_cache),
        )
    return list(search_output), {}, {}


def _answer_timing(timer: StageTimer, retrieval_timing: dict[str, int]) -> dict[str, int]:
    values = {
        "embedding_ms": retrieval_timing.get("embedding_ms", 0),
        "qdrant_search_ms": retrieval_timing.get("qdrant_search_ms", 0),
        "post_ranking_ms": retrieval_timing.get("post_ranking_ms", 0),
        "retrieval_total_ms": 0,
        "context_builder_ms": 0,
        "guardrail_ms": 0,
        "llm_ms": 0,
        "citation_validation_ms": 0,
        "output_formatting_ms": 0,
        "total_ms": 0,
    }
    values.update(timer.to_dict(include_total=True))
    return values


def _llm_metadata(
    provider: LLMProvider,
    response: LLMResponse,
    latency_ms: int,
) -> dict[str, Any]:
    return {
        "provider": provider.provider_name,
        "model": response.model or provider.model_name,
        "prompt_tokens": response.prompt_tokens,
        "completion_tokens": response.completion_tokens,
        "total_tokens": response.total_tokens,
        "latency_ms": latency_ms,
        "raw_metadata": response.raw_metadata,
    }


def _not_called_llm_metadata() -> dict[str, Any]:
    return {
        "provider": "openai_compatible",
        "model": None,
        "prompt_tokens": None,
        "completion_tokens": None,
        "total_tokens": None,
        "latency_ms": 0,
        "raw_metadata": {},
    }


def _build_configured_provider() -> LLMProvider:
    provider_name = get_env_str("LLM_PROVIDER", "openai_compatible").casefold()
    if provider_name != "openai_compatible":
        raise AnswerGenerationError(
            f"Unsupported LLM_PROVIDER={provider_name!r}. "
            "This phase supports only 'openai_compatible'."
        )
    return OpenAICompatibleProvider()


def _format_debug(result: dict[str, Any]) -> str:
    retrieval = result["retrieval"]
    guardrails = result["guardrails"]
    llm = result["llm"]
    lines = [
        f"query_intent: {retrieval['query_intent']}",
        f"retrieved_candidate_count: {retrieval['retrieved_candidate_count']}",
        f"selected_context_chunk_count: {retrieval['selected_context_chunk_count']}",
        f"query_embedding_cache_hit: {result.get('query_embedding_cache', {}).get('hit')}",
        f"query_embedding_cache_path: {_value(result.get('query_embedding_cache', {}).get('path'))}",
        f"query_embedding_cache_key: {_value(result.get('query_embedding_cache', {}).get('query_hash'))}",
        f"used_citation_ids: {result.get('used_citation_ids', [])}",
        f"unused_context_citation_ids: {result.get('unused_context_citation_ids', [])}",
        f"guardrail_refused: {guardrails['refused']}",
        f"guardrail_reason: {guardrails['reason']}",
        f"guardrail_warnings: {guardrails['warnings']}",
        f"llm_provider: {llm['provider']}",
        f"llm_model: {llm['model']}",
        f"llm_prompt_tokens: {llm['prompt_tokens']}",
        f"llm_completion_tokens: {llm['completion_tokens']}",
        f"llm_total_tokens: {llm['total_tokens']}",
        f"llm_latency_ms: {llm['latency_ms']}",
        f"latency_ms: {result['latency_ms']}",
    ]
    cache_warning = result.get("query_embedding_cache", {}).get("warning")
    if cache_warning:
        lines.append(f"query_embedding_cache_warning: {cache_warning}")
    lines.extend(["", "Timing:"])
    timing = result.get("timing", {})
    for key in (
        "embedding_ms",
        "qdrant_search_ms",
        "retrieval_total_ms",
        "post_ranking_ms",
        "context_builder_ms",
        "guardrail_ms",
        "llm_ms",
        "citation_validation_ms",
        "output_formatting_ms",
        "total_ms",
    ):
        lines.append(f"{key}: {timing.get(key, 0)}")

    if guardrails["refused"] and retrieval.get("retrieved_chunks"):
        lines.append("Nearest retrieved chunks, not sufficient for answering:")
        for chunk in retrieval["retrieved_chunks"]:
            lines.append(
                "nearest_chunk: "
                f"{chunk['chunk_id']} title={chunk['title']} "
                f"pages={chunk['pages']} "
                f"{_debug_retrieval_scores(chunk)} "
                f"adjusted_score={_score(chunk['adjusted_score'])} "
                f"reasons={chunk['ranking_reasons']}"
            )

    for chunk in retrieval.get("selected_context_chunks", []):
        lines.append(
            "selected_chunk: "
            f"[{chunk['citation_id']}] {chunk['chunk_id']} "
            f"{_debug_retrieval_scores(chunk)} "
            f"adjusted_score={_score(chunk['adjusted_score'])} "
            f"reasons={chunk['ranking_reasons']}"
        )
    unused_ids = set(result.get("unused_context_citation_ids", []))
    for chunk in retrieval.get("selected_context_chunks", []):
        if chunk["citation_id"] not in unused_ids:
            continue
        lines.append(
            "unused_context_chunk: "
            f"[{chunk['citation_id']}] {chunk['chunk_id']} "
            "reason=unused_due_to_citation_pruning"
        )
    for chunk in retrieval.get("excluded_chunks", []):
        lines.append(
            "excluded_chunk: "
            f"{chunk['chunk_id']} reason={chunk['reason']} "
            f"{_debug_retrieval_scores(chunk)} "
            f"adjusted_score={_score(chunk['adjusted_score'])}"
        )
    return "\n".join(lines)


def _select_output_citations(
    context_citations: tuple[Citation, ...],
    used_citation_ids: tuple[int, ...],
    guardrails: GuardrailResult,
    require_citations: bool,
) -> tuple[Citation, ...]:
    if guardrails.refused:
        return ()
    if used_citation_ids:
        return select_citations_by_ids(context_citations, used_citation_ids)
    if not require_citations:
        return context_citations
    return ()


def _search_result_to_debug_dict(result: SearchResult) -> dict[str, Any]:
    payload = result.payload
    return {
        "rank": result.rank,
        "candidate_rank": result.candidate_rank,
        "chunk_id": str(payload.get("chunk_id") or ""),
        "doc_id": str(payload.get("doc_id") or ""),
        "title": str(payload.get("title") or ""),
        "pages": _page_range(payload.get("page_start"), payload.get("page_end")),
        "vector_score": result.score,
        "adjusted_score": result.adjusted_score,
        "ranking_reasons": list(result.ranking_reasons),
    }


def _empty_sources_message(result: dict[str, Any]) -> str:
    if result.get("guardrails", {}).get("refused"):
        return "No sufficient sources found."
    return "No cited sources found."


def _page_range(page_start: Any, page_end: Any) -> str:
    if page_start in (None, "") and page_end in (None, ""):
        return "unknown"
    if page_start == page_end:
        return str(page_start)
    return f"{_value(page_start)}-{_value(page_end)}"


def _value(value: Any) -> str:
    if value in (None, ""):
        return "unknown"
    return str(value)


def _write_output(
    output_path: Path,
    result: dict[str, Any],
    include_debug: bool,
    include_context: bool,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.suffix == ".json":
        output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return
    output_path.write_text(
        format_markdown_output(result, include_debug=include_debug, include_context=include_context),
        encoding="utf-8",
    )


def _load_prompt(filename: str) -> str:
    path = PROMPTS_DIR / filename
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:
        raise AnswerGenerationError(f"Missing prompt file: {path}") from exc


def _citations_from_dicts(values: list[dict[str, Any]]) -> list[Citation]:
    return [Citation(**value) for value in values]


def _validate_run_config(config: AnswerRunConfig) -> None:
    if not config.question.strip():
        raise ValueError("question cannot be empty")
    if config.top_k <= 0:
        raise ValueError("top_k must be positive")
    if config.candidate_k <= 0:
        raise ValueError("candidate_k must be positive")
    if config.max_context_chars <= 0:
        raise ValueError("max_context_chars must be positive")
    if config.max_chunks <= 0:
        raise ValueError("max_chunks must be positive")
    if config.max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    if config.max_procedure_steps <= 0:
        raise ValueError("max_procedure_steps must be positive")


def _default_top_k() -> int:
    return get_env_int("RAG_RETRIEVAL_TOP_K", get_env_int("TOP_K", 8))


def _default_candidate_k() -> int:
    return get_env_int("RAG_CANDIDATE_K", get_env_int("CANDIDATE_K", 30))


def _elapsed_ms(start_time: float) -> int:
    return int((time.monotonic() - start_time) * 1000)


def _score(value: Any) -> str:
    if value is None:
        return "unknown"
    return f"{float(value):.4f}"


def _debug_retrieval_scores(chunk: dict[str, Any]) -> str:
    retrieval_score = chunk.get("retrieval_score", chunk.get("base_retrieval_score"))
    return (
        f"retrieval_score={_score(retrieval_score)} "
        f"vector_similarity={_score(chunk.get('vector_score'))}"
    )


if __name__ == "__main__":
    main()
