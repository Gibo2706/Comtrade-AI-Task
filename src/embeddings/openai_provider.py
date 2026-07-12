from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from src.config import (
    PROJECT_ROOT,
    get_env_bool,
    get_env_float,
    get_env_int,
    get_env_str,
)
from src.embeddings.query_cache import QueryEmbeddingCache, QueryEmbeddingCacheInfo


class OpenAIEmbeddingError(RuntimeError):
    """Raised when OpenAI embeddings cannot be created or validated."""


class OpenAIEmbeddingProvider:
    provider_name = "openai"

    def __init__(
        self,
        model_name: str | None = None,
        dimension: int | None = None,
        batch_size: int | None = None,
        max_retries: int | None = None,
        backoff_seconds: float | None = None,
        request_timeout_seconds: float | None = None,
        client: Any | None = None,
        query_cache: QueryEmbeddingCache | None = None,
        query_cache_enabled: bool | None = None,
        query_cache_path: Path | None = None,
    ) -> None:
        self._model_name = model_name or get_env_str("EMBEDDING_MODEL", "text-embedding-3-small")
        self._dimension = dimension if dimension is not None else get_env_int("EMBEDDING_DIMENSIONS", 1536)
        self._batch_size = batch_size if batch_size is not None else get_env_int("EMBEDDING_BATCH_SIZE", 64)
        self._max_retries = (
            get_env_int("EMBEDDING_MAX_ATTEMPTS", 1)
            if max_retries is None
            else max_retries
        )
        self._backoff_seconds = (
            get_env_float("EMBEDDING_RETRY_BACKOFF_SECONDS", 0.2)
            if backoff_seconds is None
            else backoff_seconds
        )
        self._request_timeout_seconds = (
            get_env_float("EMBEDDING_REQUEST_TIMEOUT_SECONDS", 2.0)
            if request_timeout_seconds is None
            else request_timeout_seconds
        )
        self._usage_totals = {"prompt_tokens": 0, "total_tokens": 0}
        self._last_query_cache_info = QueryEmbeddingCacheInfo(
            enabled=False,
            hit=False,
            path=None,
            query_hash=None,
        )
        self._query_cache = query_cache
        self._query_cache_enabled = (
            query_cache_enabled
            if query_cache_enabled is not None
            else get_env_bool("QUERY_EMBEDDING_CACHE_ENABLED", True)
        )
        self._query_cache_path = query_cache_path or _default_query_cache_path()

        if self._dimension <= 0:
            raise ValueError("Embedding dimension must be positive")
        if self._batch_size <= 0:
            raise ValueError("Embedding batch size must be positive")
        if self._max_retries <= 0:
            raise ValueError("OpenAI max_retries must be positive")
        if self._backoff_seconds < 0:
            raise ValueError("OpenAI backoff_seconds cannot be negative")
        if self._request_timeout_seconds <= 0:
            raise ValueError("Embedding request timeout must be positive")

        if client is not None:
            self._client = client
            return

        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise OpenAIEmbeddingError(
                "OPENAI_API_KEY is required for OpenAI embeddings. "
                "Set it in your environment or local .env file."
            )

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise OpenAIEmbeddingError(
                "The openai package is required. Install dependencies with "
                "`python -m pip install -r requirements.txt`."
            ) from exc

        self._client = OpenAI(
            api_key=api_key,
            max_retries=0,
            timeout=self._request_timeout_seconds,
        )

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def batch_size(self) -> int:
        return self._batch_size

    @property
    def usage_totals(self) -> dict[str, int]:
        return dict(self._usage_totals)

    @property
    def last_query_cache_info(self) -> QueryEmbeddingCacheInfo:
        return self._last_query_cache_info

    def embed_query(self, text: str) -> list[float]:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Query embedding input is empty")

        cache = self._get_query_cache()
        lookup = cache.get(
            query=text,
            provider=self.provider_name,
            model=self._model_name,
            dimensions=self._dimension,
        )
        self._last_query_cache_info = lookup.info
        if lookup.embedding is not None:
            return lookup.embedding

        embeddings = self.embed_texts([text])
        embedding = embeddings[0]
        self._last_query_cache_info = cache.store(
            query=text,
            provider=self.provider_name,
            model=self._model_name,
            dimensions=self._dimension,
            embedding=embedding,
        )
        return embedding

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        for index, text in enumerate(texts, start=1):
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"Embedding input at position {index} is empty")

        embeddings: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            embeddings.extend(self._embed_batch(batch))

        return embeddings

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        last_error: Exception | None = None

        for attempt in range(1, self._max_retries + 1):
            try:
                response = self._client.embeddings.create(
                    model=self._model_name,
                    input=texts,
                    encoding_format="float",
                    dimensions=self._dimension,
                )
                self._track_usage(response)
                return self._extract_embeddings(response, expected_count=len(texts))
            except Exception as exc:
                last_error = exc
                if attempt == self._max_retries or not _is_retryable_error(exc):
                    break
                time.sleep(self._backoff_seconds * (2 ** (attempt - 1)))

        raise OpenAIEmbeddingError(
            f"OpenAI embeddings call failed after {self._max_retries} attempts: {last_error}"
        ) from last_error

    def _extract_embeddings(self, response: Any, expected_count: int) -> list[list[float]]:
        data = list(getattr(response, "data", []))
        if len(data) != expected_count:
            raise OpenAIEmbeddingError(
                f"OpenAI returned {len(data)} embeddings for {expected_count} inputs"
            )

        data.sort(key=lambda item: getattr(item, "index", 0))
        embeddings = [list(item.embedding) for item in data]
        for index, embedding in enumerate(embeddings, start=1):
            if len(embedding) != self._dimension:
                raise OpenAIEmbeddingError(
                    f"Embedding at position {index} has dimension {len(embedding)}, "
                    f"expected {self._dimension}"
                )

        return embeddings

    def _track_usage(self, response: Any) -> None:
        usage = getattr(response, "usage", None)
        if usage is None:
            return

        prompt_tokens = _usage_value(usage, "prompt_tokens")
        total_tokens = _usage_value(usage, "total_tokens")
        if isinstance(prompt_tokens, int):
            self._usage_totals["prompt_tokens"] += prompt_tokens
        if isinstance(total_tokens, int):
            self._usage_totals["total_tokens"] += total_tokens

    def _get_query_cache(self) -> QueryEmbeddingCache:
        if self._query_cache is not None:
            return self._query_cache
        self._query_cache = QueryEmbeddingCache(
            path=self._query_cache_path,
            enabled=self._query_cache_enabled,
        )
        return self._query_cache


def _usage_value(usage: Any, key: str) -> Any:
    if isinstance(usage, dict):
        return usage.get(key)
    return getattr(usage, key, None)


def _is_retryable_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int):
        return status_code in {408, 409, 429} or status_code >= 500
    name = exc.__class__.__name__.casefold()
    return "timeout" in name or "connection" in name


def _default_query_cache_path() -> Path:
    value = get_env_str("QUERY_EMBEDDING_CACHE_PATH", "data/cache/query_embeddings.sqlite")
    path = Path(value)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path
