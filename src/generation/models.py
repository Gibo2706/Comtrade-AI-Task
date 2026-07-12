from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from src.retrieval.models import RetrievalMode, SearchFilters, SearchResult


DialogueOutcome = Literal[
    "grounded_answer",
    "clarification_required",
    "unsupported_refusal",
]


@dataclass(frozen=True)
class Citation:
    citation_id: int
    chunk_id: str
    doc_id: str
    title: str
    source: str
    source_url: str | None
    section: str
    page_start: int | None
    page_end: int | None
    topic: str | None
    confidentiality: str | None
    authority_rank: int | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ContextChunk:
    citation_id: int
    chunk_id: str
    doc_id: str
    title: str
    source: str
    source_url: str | None
    section: str
    page_start: int | None
    page_end: int | None
    topic: str | None
    confidentiality: str | None
    authority_rank: int | None
    text: str
    rank: int
    candidate_rank: int | None
    retrieval_score: float
    adjusted_score: float | None
    retrieval_sources: tuple[str, ...] = field(default_factory=tuple)
    vector_score: float | None = None
    lexical_score: float | None = None
    rrf_score: float | None = None
    ranking_reasons: tuple[str, ...] = field(default_factory=tuple)
    ranking_adjustments: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_search_result(cls, citation_id: int, result: SearchResult) -> "ContextChunk":
        payload = result.payload
        return cls(
            citation_id=citation_id,
            chunk_id=_string(payload.get("chunk_id")),
            doc_id=_string(payload.get("doc_id")),
            title=_string(payload.get("title")),
            source=_string(payload.get("source")),
            source_url=_optional_string(payload.get("source_url")),
            section=_string(payload.get("section")),
            page_start=_int_or_none(payload.get("page_start")),
            page_end=_int_or_none(payload.get("page_end")),
            topic=_optional_string(payload.get("topic")),
            confidentiality=_optional_string(payload.get("confidentiality")),
            authority_rank=_int_or_none(payload.get("authority_rank")),
            text=_string(payload.get("text")).strip(),
            rank=result.rank,
            candidate_rank=result.candidate_rank,
            retrieval_score=result.score,
            adjusted_score=result.adjusted_score,
            retrieval_sources=tuple(result.retrieval_sources),
            vector_score=result.vector_score,
            lexical_score=result.lexical_score,
            rrf_score=result.rrf_score,
            ranking_reasons=tuple(result.ranking_reasons),
            ranking_adjustments=dict(result.ranking_adjustments),
        )

    def to_citation(self) -> Citation:
        return Citation(
            citation_id=self.citation_id,
            chunk_id=self.chunk_id,
            doc_id=self.doc_id,
            title=self.title,
            source=self.source,
            source_url=self.source_url,
            section=self.section,
            page_start=self.page_start,
            page_end=self.page_end,
            topic=self.topic,
            confidentiality=self.confidentiality,
            authority_rank=self.authority_rank,
        )

    def to_debug_dict(self) -> dict[str, Any]:
        return {
            "citation_id": self.citation_id,
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "title": self.title,
            "source": self.source,
            "section": self.section,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "topic": self.topic,
            "confidentiality": self.confidentiality,
            "authority_rank": self.authority_rank,
            "rank": self.rank,
            "candidate_rank": self.candidate_rank,
            "retrieval_score": self.retrieval_score,
            "vector_score": self.vector_score,
            "adjusted_score": self.adjusted_score,
            "retrieval_sources": list(self.retrieval_sources),
            "lexical_score": self.lexical_score,
            "rrf_score": self.rrf_score,
            "ranking_reasons": list(self.ranking_reasons),
            "ranking_adjustments": dict(self.ranking_adjustments),
        }


@dataclass(frozen=True)
class ExcludedChunk:
    chunk_id: str
    doc_id: str
    reason: str
    rank: int
    retrieval_score: float
    vector_score: float | None
    adjusted_score: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BuiltContext:
    question: str
    chunks: tuple[ContextChunk, ...]
    context_text: str
    excluded_chunks: tuple[ExcludedChunk, ...] = field(default_factory=tuple)

    @property
    def citations(self) -> tuple[Citation, ...]:
        return tuple(chunk.to_citation() for chunk in self.chunks)


@dataclass(frozen=True)
class GuardrailResult:
    refused: bool = False
    reason: str | None = None
    warnings: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)
    outcome: DialogueOutcome = "grounded_answer"
    deterministic_answer: str | None = None

    def __post_init__(self) -> None:
        # Preserve the pre-dialogue contract: every existing refused result is
        # also an unsupported-refusal outcome even when the caller does not set
        # the new field explicitly.
        if self.refused and self.outcome != "unsupported_refusal":
            object.__setattr__(self, "outcome", "unsupported_refusal")

    def to_dict(self) -> dict[str, Any]:
        return {
            "refused": self.refused,
            "reason": self.reason,
            "outcome": self.outcome,
            "warnings": list(self.warnings),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class CitationValidationResult:
    answer_text: str
    used_citation_ids: tuple[int, ...]
    invalid_citation_ids: tuple[int, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)
    failed: bool = False


@dataclass(frozen=True)
class AnswerRunConfig:
    question: str
    retrieval_query: str | None = None
    retrieval_mode: RetrievalMode = "vector"
    filters: SearchFilters = field(default_factory=SearchFilters)
    top_k: int = 8
    candidate_k: int = 30
    hybrid_vector_top_k: int = 30
    hybrid_lexical_top_k: int = 30
    hybrid_rrf_k: int = 60
    hybrid_enable_lexical: bool = True
    max_context_chars: int = 12000
    max_chunks: int = 6
    show_context: bool = False
    debug: bool = False
    use_post_ranking: bool = True
    temperature: float = 0.1
    max_tokens: int = 700
    min_vector_score: float = 0.25
    min_adjusted_score: float = 0.30
    require_citations: bool = True
    concise_answers: bool = True
    max_procedure_steps: int = 7
    conversation_context: tuple[dict[str, str], ...] = field(default_factory=tuple)
    dialogue_context: dict[str, Any] = field(default_factory=dict)


def _string(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _optional_string(value: Any) -> str | None:
    if value in (None, ""):
        return None
    return str(value)


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
