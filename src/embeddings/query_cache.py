from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class QueryEmbeddingCacheError(RuntimeError):
    """Raised when the local query embedding cache cannot be used safely."""


@dataclass(frozen=True)
class QueryEmbeddingCacheInfo:
    enabled: bool
    hit: bool
    path: str | None
    query_hash: str | None
    invalidated: bool = False
    warning: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class QueryEmbeddingCacheLookup:
    embedding: list[float] | None
    info: QueryEmbeddingCacheInfo


class QueryEmbeddingCache:
    def __init__(self, path: Path, enabled: bool = True) -> None:
        self.path = path
        self.enabled = enabled

    def get(
        self,
        query: str,
        provider: str,
        model: str,
        dimensions: int,
    ) -> QueryEmbeddingCacheLookup:
        query_hash = cache_key(
            query=query,
            provider=provider,
            model=model,
            dimensions=dimensions,
        )
        if not self.enabled:
            return QueryEmbeddingCacheLookup(
                embedding=None,
                info=QueryEmbeddingCacheInfo(
                    enabled=False,
                    hit=False,
                    path=str(self.path),
                    query_hash=query_hash,
                ),
            )

        self._ensure_schema()
        now = _utc_now()
        try:
            with sqlite3.connect(self.path) as connection:
                row = connection.execute(
                    """
                    SELECT embedding_json
                    FROM query_embeddings
                    WHERE query_hash = ?
                    """,
                    (query_hash,),
                ).fetchone()
                if row is None:
                    return QueryEmbeddingCacheLookup(
                        embedding=None,
                        info=QueryEmbeddingCacheInfo(
                            enabled=True,
                            hit=False,
                            path=str(self.path),
                            query_hash=query_hash,
                        ),
                    )

                embedding = _loads_embedding(row[0])
                if len(embedding) != dimensions:
                    connection.execute(
                        "DELETE FROM query_embeddings WHERE query_hash = ?",
                        (query_hash,),
                    )
                    return QueryEmbeddingCacheLookup(
                        embedding=None,
                        info=QueryEmbeddingCacheInfo(
                            enabled=True,
                            hit=False,
                            path=str(self.path),
                            query_hash=query_hash,
                            invalidated=True,
                            warning=(
                                "Cached query embedding dimension did not match "
                                f"expected {dimensions}; cache row was removed."
                            ),
                        ),
                    )

                connection.execute(
                    """
                    UPDATE query_embeddings
                    SET last_used_at = ?, hit_count = hit_count + 1
                    WHERE query_hash = ?
                    """,
                    (now, query_hash),
                )
        except (sqlite3.Error, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise QueryEmbeddingCacheError(
                f"Query embedding cache at {self.path} could not be read safely: {exc}"
            ) from exc

        return QueryEmbeddingCacheLookup(
            embedding=embedding,
            info=QueryEmbeddingCacheInfo(
                enabled=True,
                hit=True,
                path=str(self.path),
                query_hash=query_hash,
            ),
        )

    def store(
        self,
        query: str,
        provider: str,
        model: str,
        dimensions: int,
        embedding: list[float],
    ) -> QueryEmbeddingCacheInfo:
        query_hash = cache_key(
            query=query,
            provider=provider,
            model=model,
            dimensions=dimensions,
        )
        if not self.enabled:
            return QueryEmbeddingCacheInfo(
                enabled=False,
                hit=False,
                path=str(self.path),
                query_hash=query_hash,
            )
        if len(embedding) != dimensions:
            raise QueryEmbeddingCacheError(
                f"Cannot cache query embedding with dimension {len(embedding)}; "
                f"expected {dimensions}."
            )

        self._ensure_schema()
        now = _utc_now()
        normalized_query = normalize_query(query)
        try:
            with sqlite3.connect(self.path) as connection:
                connection.execute(
                    """
                    INSERT OR REPLACE INTO query_embeddings (
                        query_hash,
                        normalized_query,
                        embedding_provider,
                        embedding_model,
                        embedding_dimensions,
                        embedding_json,
                        created_at,
                        last_used_at,
                        hit_count
                    )
                    VALUES (?, ?, ?, ?, ?, ?, COALESCE(
                        (SELECT created_at FROM query_embeddings WHERE query_hash = ?),
                        ?
                    ), ?, COALESCE(
                        (SELECT hit_count FROM query_embeddings WHERE query_hash = ?),
                        0
                    ))
                    """,
                    (
                        query_hash,
                        normalized_query,
                        provider,
                        model,
                        dimensions,
                        json.dumps(embedding, separators=(",", ":")),
                        query_hash,
                        now,
                        now,
                        query_hash,
                    ),
                )
        except sqlite3.Error as exc:
            raise QueryEmbeddingCacheError(
                f"Query embedding cache at {self.path} could not be written: {exc}"
            ) from exc

        return QueryEmbeddingCacheInfo(
            enabled=True,
            hit=False,
            path=str(self.path),
            query_hash=query_hash,
        )

    def _ensure_schema(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(self.path) as connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS query_embeddings (
                        query_hash TEXT PRIMARY KEY,
                        normalized_query TEXT NOT NULL,
                        embedding_provider TEXT NOT NULL,
                        embedding_model TEXT NOT NULL,
                        embedding_dimensions INTEGER NOT NULL,
                        embedding_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        last_used_at TEXT NOT NULL,
                        hit_count INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_query_embeddings_model
                    ON query_embeddings (
                        embedding_provider,
                        embedding_model,
                        embedding_dimensions
                    )
                    """
                )
        except sqlite3.Error as exc:
            raise QueryEmbeddingCacheError(
                f"Query embedding cache schema could not be initialized at {self.path}: {exc}"
            ) from exc


def normalize_query(query: str) -> str:
    return re.sub(r"\s+", " ", query.casefold()).strip()


def cache_key(query: str, provider: str, model: str, dimensions: int) -> str:
    normalized = normalize_query(query)
    material = "|".join([provider, model, str(dimensions), normalized])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _loads_embedding(value: str) -> list[float]:
    raw = json.loads(value)
    if not isinstance(raw, list):
        raise ValueError("cached embedding is not a JSON list")
    return [float(item) for item in raw]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
