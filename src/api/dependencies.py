from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.api.schemas import AskRequest
from src.config import PROJECT_ROOT, get_env_bool, get_env_float, get_env_int, get_env_str
from src.generation.answer_service import AnswerOptions, generate_answer_result
from src.generation.streaming import AnswerStreamEvent, stream_answer_result
from src.retrieval.models import SearchFilters
from src.storage.repositories import AppRepository
from src.version import PROJECT_VERSION


AnswerGenerator = Callable[[AskRequest], dict[str, Any]]
AnswerStreamGenerator = Callable[[AskRequest], Iterator[AnswerStreamEvent]]
HealthStatus = dict[str, str]


@dataclass(frozen=True)
class ApiSettings:
    host: str
    port: int
    reload: bool
    cors_origins: tuple[str, ...]
    database_path: Path
    store_conversations: bool
    store_debug: bool


def get_api_settings() -> ApiSettings:
    configured_database_path = Path(get_env_str("API_DATABASE_PATH", "data/app/app.sqlite"))
    if not configured_database_path.is_absolute():
        configured_database_path = PROJECT_ROOT / configured_database_path

    return ApiSettings(
        host=get_env_str("API_HOST", "127.0.0.1"),
        port=get_env_int("API_PORT", 8000),
        reload=get_env_bool("API_RELOAD", True),
        cors_origins=_parse_cors_origins(
            get_env_str(
                "API_CORS_ORIGINS",
                "http://localhost:8501,http://localhost:3000,http://localhost:5173",
            )
        ),
        database_path=configured_database_path,
        store_conversations=get_env_bool("API_STORE_CONVERSATIONS", True),
        store_debug=get_env_bool("API_STORE_DEBUG", False),
    )


async def get_repository() -> AppRepository:
    return _repository_for_path(str(get_api_settings().database_path.resolve()))


async def get_answer_generator() -> AnswerGenerator:
    return _generate_answer_from_request


async def get_answer_stream_generator() -> AnswerStreamGenerator:
    return _stream_answer_from_request


def get_health_checker() -> HealthStatus:
    return _check_health()


@lru_cache(maxsize=8)
def _repository_for_path(database_path: str) -> AppRepository:
    return AppRepository(Path(database_path))


def _generate_answer_from_request(request: AskRequest) -> dict[str, Any]:
    options = _answer_options_from_request(request)
    return generate_answer_result(request.question, options=options).to_dict()


def _stream_answer_from_request(request: AskRequest) -> Iterator[AnswerStreamEvent]:
    options = _answer_options_from_request(request)
    return stream_answer_result(options.to_run_config(request.question))


def _answer_options_from_request(request: AskRequest) -> AnswerOptions:
    options = AnswerOptions(
        retrieval_mode=request.retrieval_mode,
        filters=_search_filters_from_request(request),
        retrieval_query=getattr(request, "_retrieval_query", None),
        top_k=request.top_k,
        candidate_k=request.candidate_k,
        hybrid_vector_top_k=get_env_int("HYBRID_VECTOR_TOP_K", 30),
        hybrid_lexical_top_k=get_env_int("HYBRID_LEXICAL_TOP_K", 30),
        hybrid_rrf_k=get_env_int("HYBRID_RRF_K", 60),
        hybrid_enable_lexical=get_env_bool("HYBRID_ENABLE_LEXICAL", True),
        max_context_chars=request.max_context_chars,
        max_chunks=request.max_chunks,
        include_debug=request.include_debug,
        show_context=False,
        use_post_ranking=not request.no_post_ranking,
        temperature=get_env_float("LLM_TEMPERATURE", 0.1),
        max_tokens=get_env_int("LLM_MAX_TOKENS", 2500),
        min_vector_score=get_env_float("RAG_MIN_VECTOR_SCORE", 0.25),
        min_adjusted_score=get_env_float("RAG_MIN_ADJUSTED_SCORE", 0.30),
        require_citations=get_env_bool("RAG_REQUIRE_CITATIONS", True),
        concise_answers=request.concise,
        max_procedure_steps=get_env_int("RAG_MAX_PROCEDURE_STEPS", 7),
        conversation_context=tuple(getattr(request, "_conversation_context", [])),
        dialogue_context=dict(getattr(request, "_dialogue_context", {})),
    )
    return options


def _search_filters_from_request(request: AskRequest) -> SearchFilters:
    filters = request.filters
    if filters is None:
        return SearchFilters()
    source_types = (filters.source_type,) if filters.source_type else ()
    return SearchFilters(
        topic=filters.topic,
        subtopic=filters.subtopic,
        confidentiality=filters.confidentiality,
        source_types=source_types,
        authority_rank_lte=filters.authority_rank_lte,
    )


def _check_health() -> dict[str, str]:
    settings = get_api_settings()
    repository = _repository_for_path(str(settings.database_path.resolve()))
    database_status = "ok" if repository.healthcheck() else "error"
    qdrant_status = _check_qdrant_status()
    status = "ok" if database_status == "ok" and qdrant_status == "ok" else "degraded"
    return {
        "version": PROJECT_VERSION,
        "status": status,
        "qdrant": qdrant_status,
        "database": database_status,
        "embedding_provider": get_env_str("EMBEDDING_PROVIDER", "openai"),
        "llm_provider": get_env_str("LLM_PROVIDER", "openai_compatible"),
        "collection": get_env_str("QDRANT_COLLECTION", "enterprise_knowledge"),
        "streaming": "enabled" if get_env_bool("LLM_STREAMING_ENABLED", True) else "disabled",
    }


def _check_qdrant_status() -> str:
    try:
        from qdrant_client import QdrantClient
    except ImportError:
        return "unavailable"

    try:
        client = QdrantClient(
            url=get_env_str("QDRANT_URL", "http://localhost:6333"),
            timeout=2,
        )
        exists = client.collection_exists(
            collection_name=get_env_str("QDRANT_COLLECTION", "enterprise_knowledge")
        )
    except Exception:
        return "error"
    return "ok" if exists else "missing"


def _parse_cors_origins(value: str) -> tuple[str, ...]:
    origins = tuple(origin.strip() for origin in value.split(",") if origin.strip())
    if not origins:
        return ("http://localhost:8501", "http://localhost:3000", "http://localhost:5173")
    return origins
