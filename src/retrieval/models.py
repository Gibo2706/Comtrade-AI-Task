from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


RetrievalMode = Literal["vector", "lexical", "hybrid"]


@dataclass(frozen=True)
class SearchFilters:
    topic: str | None = None
    subtopic: str | None = None
    department: str | None = None
    confidentiality: str | None = None
    source_types: tuple[str, ...] = field(default_factory=tuple)
    authority_rank_lte: int | None = None


@dataclass(frozen=True)
class SearchResult:
    rank: int
    score: float
    payload: dict[str, Any]
    adjusted_score: float | None = None
    ranking_reasons: tuple[str, ...] = field(default_factory=tuple)
    ranking_adjustments: dict[str, float] = field(default_factory=dict)
    candidate_rank: int | None = None
    retrieval_source: str = "vector"
    retrieval_sources: tuple[str, ...] = field(default_factory=lambda: ("vector",))
    vector_score: float | None = None
    lexical_score: float | None = None
    rrf_score: float | None = None

    @classmethod
    def from_qdrant_point(cls, rank: int, point: Any) -> "SearchResult":
        payload = getattr(point, "payload", None) or {}
        score = float(getattr(point, "score", 0.0))
        return cls(
            rank=rank,
            score=score,
            payload=dict(payload),
            candidate_rank=rank,
            retrieval_source="vector",
            retrieval_sources=("vector",),
            vector_score=score,
        )


@dataclass(frozen=True)
class QueryIntent:
    query_type: str
    detected_topics: tuple[str, ...] = field(default_factory=tuple)
    prefer_internal: bool = False
    is_procedural: bool = False
    is_request_or_approval: bool = False
    is_incident_or_security_action: bool = False


@dataclass(frozen=True)
class SemanticSearchDiagnostics:
    timing: dict[str, int] = field(default_factory=dict)
    query_embedding_cache: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SemanticSearchRun:
    results: list[SearchResult]
    diagnostics: SemanticSearchDiagnostics = field(default_factory=SemanticSearchDiagnostics)
