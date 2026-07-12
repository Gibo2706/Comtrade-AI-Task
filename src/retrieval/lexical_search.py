from __future__ import annotations

import argparse
import json
import math
import re
import sys
import threading
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.config import CHUNKS_PATH, get_env_int, load_environment
from src.observability.timing import StageTimer
from src.retrieval.models import SearchFilters, SearchResult, SemanticSearchDiagnostics, SemanticSearchRun
from src.retrieval.semantic_search import format_search_results


TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
IMPORTANT_TOKENS = {
    "mfa",
    "vpn",
    "p1",
    "p2",
    "sev2",
    "admin",
    "access",
    "software",
    "laptop",
    "phishing",
}
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "can",
    "do",
    "for",
    "from",
    "how",
    "i",
    "if",
    "in",
    "is",
    "it",
    "my",
    "of",
    "on",
    "or",
    "the",
    "to",
    "was",
    "what",
    "when",
    "who",
    "with",
}


@dataclass(frozen=True)
class LexicalDocument:
    payload: dict[str, Any]
    tokens: Counter[str]
    length: int
    searchable_text: str
    metadata_text: str


@dataclass(frozen=True)
class LexicalScoredDocument:
    document: LexicalDocument
    raw_score: float
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class LexicalIndexFileSignature:
    mtime_ns: int
    ctime_ns: int
    size: int


@dataclass(frozen=True)
class LexicalIndexCacheEntry:
    signature: LexicalIndexFileSignature
    index: "LexicalSearchIndex"


_LEXICAL_INDEX_CACHE: dict[Path, LexicalIndexCacheEntry] = {}
_LEXICAL_INDEX_CACHE_LOCK = threading.RLock()


class LexicalSearchIndex:
    def __init__(
        self,
        documents: list[LexicalDocument],
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.documents = documents
        self.k1 = k1
        self.b = b
        self.document_count = len(documents)
        self.average_document_length = _average_document_length(documents)
        self.document_frequency = _document_frequency(documents)

    @classmethod
    def from_jsonl(cls, chunks_path: Path = CHUNKS_PATH) -> "LexicalSearchIndex":
        return cls(load_lexical_documents(chunks_path))

    @classmethod
    def from_payloads(cls, payloads: list[dict[str, Any]]) -> "LexicalSearchIndex":
        return cls([_document_from_payload(payload) for payload in payloads])

    def search(self, query: str, top_k: int, filters: SearchFilters) -> list[SearchResult]:
        if not query.strip():
            raise ValueError("Search query cannot be empty")
        if top_k <= 0:
            raise ValueError("top_k must be positive")

        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        scored = [
            scored_document
            for document in self.documents
            if _matches_filters(document.payload, filters)
            if (scored_document := self._score_document(query, query_tokens, document)).raw_score > 0
        ]
        scored.sort(key=lambda item: _sort_key(item), reverse=True)
        return _to_search_results(scored[:top_k])

    def _score_document(
        self,
        query: str,
        query_tokens: list[str],
        document: LexicalDocument,
    ) -> LexicalScoredDocument:
        token_counts = Counter(query_tokens)
        score = 0.0
        matched_terms = 0
        for token, query_count in token_counts.items():
            term_frequency = document.tokens.get(token, 0)
            if term_frequency <= 0:
                continue
            matched_terms += 1
            score += query_count * self._bm25_term_score(token, term_frequency, document.length)

        reasons: list[str] = []
        if matched_terms:
            reasons.append("bm25_term_match")
            score += min(0.08, matched_terms * 0.015)

        field_boost = _metadata_field_boost(query_tokens, document.payload)
        if field_boost:
            score += field_boost
            reasons.append("metadata_field_match")

        phrase_boost = _phrase_boost(query, document)
        if phrase_boost:
            score += phrase_boost
            reasons.append("exact_phrase_boost")

        important_matches = IMPORTANT_TOKENS.intersection(token_counts).intersection(document.tokens)
        if important_matches:
            score += min(0.12, len(important_matches) * 0.03)
            reasons.append("important_keyword_match")

        priority = str(document.payload.get("retrieval_priority") or "").casefold()
        if priority == "high":
            score += 0.03
            reasons.append("high_retrieval_priority")
        elif priority == "low":
            score -= 0.02
            reasons.append("low_retrieval_priority_penalty")

        return LexicalScoredDocument(
            document=document,
            raw_score=max(score, 0.0),
            reasons=tuple(dict.fromkeys(reasons)),
        )

    def _bm25_term_score(self, token: str, term_frequency: int, document_length: int) -> float:
        doc_frequency = self.document_frequency.get(token, 0)
        if doc_frequency <= 0 or self.document_count <= 0:
            return 0.0

        idf = math.log(((self.document_count - doc_frequency + 0.5) / (doc_frequency + 0.5)) + 1.0)
        denominator = term_frequency + self.k1 * (
            1.0 - self.b + self.b * (document_length / self.average_document_length)
        )
        return idf * ((term_frequency * (self.k1 + 1.0)) / denominator)


def run_lexical_search(
    query: str,
    top_k: int,
    filters: SearchFilters,
    chunks_path: Path = CHUNKS_PATH,
) -> list[SearchResult]:
    return run_lexical_search_with_diagnostics(
        query=query,
        top_k=top_k,
        filters=filters,
        chunks_path=chunks_path,
    ).results


def run_lexical_search_with_diagnostics(
    query: str,
    top_k: int,
    filters: SearchFilters,
    chunks_path: Path = CHUNKS_PATH,
) -> SemanticSearchRun:
    timer = StageTimer()
    with timer.stage("lexical_index_ms"):
        index, cache_diagnostics = get_cached_lexical_index(chunks_path)
    with timer.stage("lexical_search_ms"):
        results = index.search(query=query, top_k=top_k, filters=filters)
    return SemanticSearchRun(
        results=results,
        diagnostics=SemanticSearchDiagnostics(
            timing=timer.to_dict(include_total=True),
            query_embedding_cache={},
            metadata={"lexical_index_cache": cache_diagnostics},
        ),
    )


def get_cached_lexical_index(
    chunks_path: Path = CHUNKS_PATH,
) -> tuple[LexicalSearchIndex, dict[str, Any]]:
    resolved_path = chunks_path.resolve()
    with _LEXICAL_INDEX_CACHE_LOCK:
        signature = _file_signature(resolved_path)
        cached = _LEXICAL_INDEX_CACHE.get(resolved_path)
        if cached and cached.signature == signature:
            return cached.index, _cache_diagnostics(
                hit=True,
                invalidated=False,
                signature=signature,
                document_count=cached.index.document_count,
            )

        invalidated = cached is not None
        index, stable_signature = _build_stable_index(resolved_path)
        _LEXICAL_INDEX_CACHE[resolved_path] = LexicalIndexCacheEntry(
            signature=stable_signature,
            index=index,
        )
        return index, _cache_diagnostics(
            hit=False,
            invalidated=invalidated,
            signature=stable_signature,
            document_count=index.document_count,
        )


def clear_lexical_index_cache() -> None:
    """Clear the process cache; intended for tests and controlled reloads."""
    with _LEXICAL_INDEX_CACHE_LOCK:
        _LEXICAL_INDEX_CACHE.clear()


def _build_stable_index(path: Path) -> tuple[LexicalSearchIndex, LexicalIndexFileSignature]:
    for _ in range(2):
        before = _file_signature(path)
        index = LexicalSearchIndex.from_jsonl(path)
        after = _file_signature(path)
        if before == after:
            return index, after
    raise RuntimeError(f"Chunk file changed while building lexical index: {path.name}")


def _file_signature(path: Path) -> LexicalIndexFileSignature:
    stat = path.stat()
    return LexicalIndexFileSignature(
        mtime_ns=stat.st_mtime_ns,
        ctime_ns=stat.st_ctime_ns,
        size=stat.st_size,
    )


def _cache_diagnostics(
    *,
    hit: bool,
    invalidated: bool,
    signature: LexicalIndexFileSignature,
    document_count: int,
) -> dict[str, Any]:
    return {
        "enabled": True,
        "hit": hit,
        "invalidated": invalidated,
        "freshness": {
            "mtime_ns": signature.mtime_ns,
            "ctime_ns": signature.ctime_ns,
            "size": signature.size,
        },
        "document_count": document_count,
    }


def load_lexical_documents(chunks_path: Path = CHUNKS_PATH) -> list[LexicalDocument]:
    documents: list[LexicalDocument] = []
    with chunks_path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number} in {chunks_path}") from exc
            if not isinstance(payload, dict):
                raise ValueError(f"Chunk line {line_number} must be a JSON object")
            documents.append(_document_from_payload(payload))
    return documents


def tokenize(value: str) -> list[str]:
    tokens: list[str] = []
    for token in TOKEN_PATTERN.findall(value.casefold()):
        if token in IMPORTANT_TOKENS:
            tokens.append(token)
            continue
        if len(token) < 3:
            continue
        if token in STOPWORDS:
            continue
        tokens.append(token)
    return tokens


def build_parser(default_top_k: int) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run local lexical BM25-style search over chunks.jsonl.")
    parser.add_argument("query", help="Natural-language search query")
    parser.add_argument("--top-k", type=int, default=default_top_k)
    parser.add_argument("--filter-topic")
    parser.add_argument("--filter-subtopic")
    parser.add_argument("--filter-confidentiality")
    parser.add_argument("--filter-source-type", action="append", default=[])
    parser.add_argument("--authority-rank-lte", type=int)
    parser.add_argument("--chunks-path", type=Path, default=CHUNKS_PATH)
    parser.add_argument("--debug", action="store_true")
    return parser


def main() -> None:
    load_environment()
    parser = build_parser(default_top_k=get_env_int("TOP_K", 8))
    args = parser.parse_args()
    filters = SearchFilters(
        topic=args.filter_topic,
        subtopic=args.filter_subtopic,
        confidentiality=args.filter_confidentiality,
        source_types=tuple(args.filter_source_type),
        authority_rank_lte=args.authority_rank_lte,
    )

    try:
        search_run = run_lexical_search_with_diagnostics(
            query=args.query,
            top_k=args.top_k,
            filters=filters,
            chunks_path=args.chunks_path,
        )
    except Exception as exc:
        print(f"Lexical search failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    print(
        format_search_results(
            search_run.results,
            use_post_ranking=True,
            debug_ranking=args.debug,
            timing=search_run.diagnostics.timing,
            query_embedding_cache=None,
        )
    )


def _document_from_payload(payload: dict[str, Any]) -> LexicalDocument:
    text = _field(payload, "text")
    title = _field(payload, "title")
    section = _field(payload, "section")
    topic = _field(payload, "topic")
    subtopic = _field(payload, "subtopic")
    doc_id = _field(payload, "doc_id")
    source = _field(payload, "source")
    metadata_text = " ".join([title, section, topic, subtopic, doc_id, source])
    tokens = Counter(tokenize(text))
    for field_value, weight in (
        (title, 3),
        (section, 2),
        (topic, 2),
        (subtopic, 2),
        (doc_id, 1),
    ):
        for token in tokenize(field_value):
            tokens.update([token] * weight)
    length = max(1, sum(tokens.values()))
    searchable_text = f"{metadata_text} {text}".casefold()
    return LexicalDocument(
        payload=dict(payload),
        tokens=tokens,
        length=length,
        searchable_text=searchable_text,
        metadata_text=metadata_text.casefold(),
    )


def _average_document_length(documents: list[LexicalDocument]) -> float:
    if not documents:
        return 1.0
    return max(1.0, sum(document.length for document in documents) / len(documents))


def _document_frequency(documents: list[LexicalDocument]) -> dict[str, int]:
    frequencies: dict[str, int] = {}
    for document in documents:
        for token in document.tokens:
            frequencies[token] = frequencies.get(token, 0) + 1
    return frequencies


def _to_search_results(scored: list[LexicalScoredDocument]) -> list[SearchResult]:
    if not scored:
        return []
    top_score = max(item.raw_score for item in scored) or 1.0
    results: list[SearchResult] = []
    for rank, item in enumerate(scored, start=1):
        normalized_score = round(item.raw_score / top_score, 6)
        results.append(
            SearchResult(
                rank=rank,
                score=normalized_score,
                payload=dict(item.document.payload),
                adjusted_score=None,
                ranking_reasons=item.reasons,
                candidate_rank=rank,
                retrieval_source="lexical",
                retrieval_sources=("lexical",),
                vector_score=None,
                lexical_score=round(item.raw_score, 6),
            )
        )
    return results


def _matches_filters(payload: dict[str, Any], filters: SearchFilters) -> bool:
    if filters.topic and str(payload.get("topic") or "") != filters.topic:
        return False
    if filters.subtopic and str(payload.get("subtopic") or "") != filters.subtopic:
        return False
    if filters.department and str(payload.get("department") or "") != filters.department:
        return False
    if filters.confidentiality and str(payload.get("confidentiality") or "") != filters.confidentiality:
        return False
    if filters.source_types and str(payload.get("source_type") or "") not in filters.source_types:
        return False
    if filters.authority_rank_lte is not None:
        try:
            authority_rank = int(payload.get("authority_rank"))
        except (TypeError, ValueError):
            return False
        if authority_rank > filters.authority_rank_lte:
            return False
    return True


def _metadata_field_boost(query_tokens: list[str], payload: dict[str, Any]) -> float:
    metadata_tokens = set(
        tokenize(
            " ".join(
                [
                    _field(payload, "title"),
                    _field(payload, "section"),
                    _field(payload, "topic"),
                    _field(payload, "subtopic"),
                    _field(payload, "doc_id"),
                ]
            )
        )
    )
    matches = metadata_tokens.intersection(query_tokens)
    return min(0.2, len(matches) * 0.04)


def _phrase_boost(query: str, document: LexicalDocument) -> float:
    normalized_query = _normalize_phrase(query)
    if len(normalized_query) < 6:
        return 0.0
    title = _normalize_phrase(_field(document.payload, "title"))
    section = _normalize_phrase(_field(document.payload, "section"))
    text = _normalize_phrase(_field(document.payload, "text"))
    if normalized_query in title:
        return 0.35
    if normalized_query in section:
        return 0.25
    if normalized_query in text:
        return 0.18
    return 0.0


def _normalize_phrase(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", value.casefold())).strip()


def _sort_key(item: LexicalScoredDocument) -> tuple[float, str]:
    payload = item.document.payload
    return (item.raw_score, str(payload.get("chunk_id") or ""))


def _field(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    return "" if value is None else str(value)


if __name__ == "__main__":
    main()
