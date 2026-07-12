from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from src.generation.models import BuiltContext, ContextChunk, ExcludedChunk
from src.retrieval.models import QueryIntent, SearchResult
from src.retrieval.query_intent import classify_query


LOW_VALUE_SECTION_SIGNALS = {
    "table of contents",
    "contents",
    "references",
    "resources",
    "additional resources",
    "appendix",
}

LOW_VALUE_TEXT_SIGNALS = (
    "table of contents",
    "this publication is available free of charge",
    "copyright",
    "disclaimer",
    "revision history",
    "document history",
    "how to cite this",
    "all comments are subject to release",
)

PRIMARY_DOC_IDS_BY_QUERY_TYPE = {
    "access_request": ("int_internal_access_request_process",),
    "security_incident": ("int_internal_security_escalation_matrix",),
    "service_desk_sla": ("int_internal_it_service_catalog",),
    "software_request": ("int_internal_software_request_process",),
}

SUPPORT_DOC_IDS_BY_QUERY_TYPE = {
    "access_request": ("pub_trinity_user_access_management_policy",),
    "service_desk_sla": ("pub_eu_oots_service_desk_sla",),
    "software_request": ("pub_new_hampshire_non_standard_software_request_procedure",),
}

SUPPORT_TOPICS_BY_QUERY_TYPE = {
    "access_request": ("access_management",),
    "security_incident": ("phishing", "incident_response", "mfa_authentication"),
    "service_desk_sla": ("service_desk_sla",),
    "software_request": ("software_request",),
}


def build_context(
    question: str,
    ranked_results: Iterable[SearchResult],
    max_chunks: int = 6,
    max_context_chars: int = 12000,
    debug: bool = False,
    intent: QueryIntent | None = None,
) -> BuiltContext:
    if max_chunks <= 0:
        raise ValueError("max_chunks must be positive")
    if max_context_chars <= 0:
        raise ValueError("max_context_chars must be positive")

    query_intent = intent or classify_query(question)
    selected: list[ContextChunk] = []
    excluded: list[ExcludedChunk] = []
    context_blocks: list[str] = []
    selected_chunk_ids: set[str] = set()
    candidates = _prepare_candidates(
        ranked_results=_ordered_for_context(query_intent, ranked_results),
        debug=debug,
        excluded=excluded,
    )
    selected_support_chunk_id: str | None = None

    primary_candidate = _best_primary_candidate(query_intent, candidates)
    if primary_candidate is not None:
        _try_select(
            candidate=primary_candidate,
            selected=selected,
            selected_chunk_ids=selected_chunk_ids,
            context_blocks=context_blocks,
            max_chunks=max_chunks,
            max_context_chars=max_context_chars,
            debug=debug,
            excluded=excluded,
        )

    if _should_select_internal_core_before_support(query_intent):
        for internal_candidate in _best_internal_core_candidates(
            query_intent,
            candidates,
            selected_chunk_ids,
        ):
            if len(selected) >= max_chunks:
                break
            if _try_select(
                candidate=internal_candidate,
                selected=selected,
                selected_chunk_ids=selected_chunk_ids,
                context_blocks=context_blocks,
                max_chunks=max_chunks,
                max_context_chars=max_context_chars,
                debug=debug,
                excluded=excluded,
            ):
                break

    support_candidate = _best_support_candidate(query_intent, candidates)
    if support_candidate is not None and len(selected) < max_chunks:
        if _try_select(
            candidate=support_candidate,
            selected=selected,
            selected_chunk_ids=selected_chunk_ids,
            context_blocks=context_blocks,
            max_chunks=max_chunks,
            max_context_chars=max_context_chars,
            debug=debug,
            excluded=excluded,
        ):
            selected_support_chunk_id = support_candidate.chunk_id

    for candidate in candidates:
        if candidate.chunk_id in selected_chunk_ids:
            continue
        if _less_relevant_than_selected_support(
            query_intent,
            candidate,
            selected_support_chunk_id,
            candidates,
        ):
            _exclude_candidate(
                debug,
                excluded,
                candidate,
                "less_relevant_than_selected_supporting_source",
            )
            continue
        if (
            support_candidate is not None
            and support_candidate.chunk_id not in selected_chunk_ids
            and candidate.chunk_id != support_candidate.chunk_id
            and len(selected) >= max_chunks - 1
        ):
            _exclude_candidate(debug, excluded, candidate, "reserved_support_budget")
            continue
        _try_select(
            candidate=candidate,
            selected=selected,
            selected_chunk_ids=selected_chunk_ids,
            context_blocks=context_blocks,
            max_chunks=max_chunks,
            max_context_chars=max_context_chars,
            debug=debug,
            excluded=excluded,
        )

    return BuiltContext(
        question=question,
        chunks=tuple(selected),
        context_text=_join_blocks(context_blocks),
        excluded_chunks=tuple(excluded if debug else []),
    )


def _prepare_candidates(
    ranked_results: list[SearchResult],
    debug: bool,
    excluded: list[ExcludedChunk],
) -> list[ContextChunk]:
    candidates: list[ContextChunk] = []
    seen_chunk_ids: set[str] = set()

    for result in ranked_results:
        payload = result.payload
        chunk_id = str(payload.get("chunk_id") or "")
        if not chunk_id:
            _exclude(debug, excluded, result, "missing_chunk_id")
            continue
        if chunk_id in seen_chunk_ids:
            _exclude(debug, excluded, result, "duplicate_chunk_id")
            continue

        text = str(payload.get("text") or "").strip()
        if not text:
            _exclude(debug, excluded, result, "empty_text")
            continue
        if _is_low_value_chunk(payload):
            _exclude(debug, excluded, result, "low_value_chunk")
            continue

        candidate = ContextChunk.from_search_result(
            citation_id=0,
            result=result,
        )
        seen_chunk_ids.add(chunk_id)
        candidates.append(candidate)
    return candidates


def _try_select(
    candidate: ContextChunk,
    selected: list[ContextChunk],
    selected_chunk_ids: set[str],
    context_blocks: list[str],
    max_chunks: int,
    max_context_chars: int,
    debug: bool,
    excluded: list[ExcludedChunk],
) -> bool:
    if len(selected) >= max_chunks:
        _exclude_candidate(debug, excluded, candidate, "max_chunks_reached")
        return False
    if candidate.chunk_id in selected_chunk_ids:
        return False
    if _overlaps_selected(candidate, selected):
        _exclude_candidate(debug, excluded, candidate, "duplicate_or_overlapping_context")
        return False

    selected_candidate = replace(candidate, citation_id=len(selected) + 1)
    block = format_context_block(selected_candidate)
    next_context_text = _join_blocks([*context_blocks, block])
    if len(next_context_text) > max_context_chars:
        _exclude_candidate(debug, excluded, candidate, "context_char_budget_exceeded")
        return False

    selected.append(selected_candidate)
    context_blocks.append(block)
    selected_chunk_ids.add(candidate.chunk_id)
    return True


def format_context_block(chunk: ContextChunk) -> str:
    return "\n".join(
        [
            f"[{chunk.citation_id}]",
            f"Title: {_value(chunk.title)}",
            f"Source: {_value(chunk.source)}",
            f"Section: {_value(chunk.section)}",
            f"Pages: {_page_range(chunk.page_start, chunk.page_end)}",
            f"Document ID: {_value(chunk.doc_id)}",
            f"Chunk ID: {_value(chunk.chunk_id)}",
            f"Confidentiality: {_value(chunk.confidentiality)}",
            "Text:",
            chunk.text,
        ]
    )


def _ordered_for_context(
    intent: QueryIntent,
    ranked_results: Iterable[SearchResult],
) -> list[SearchResult]:
    results = list(ranked_results)
    results.sort(key=lambda result: _context_sort_key(intent, result), reverse=True)
    return results


def _context_sort_key(intent: QueryIntent, result: SearchResult) -> tuple[float, float, float, float]:
    payload = result.payload
    adjusted_score = result.adjusted_score if result.adjusted_score is not None else result.score
    authority_rank = _int_payload(payload.get("authority_rank"))
    internal_preference = 1.0 if intent.prefer_internal and authority_rank == 1 else 0.0
    primary_relevance = _primary_relevance(intent, payload)
    support_relevance = _support_relevance(intent, payload)
    topic_match = 1.0 if str(payload.get("topic") or "") in intent.detected_topics else 0.0
    original_order = -float(result.rank)
    return (
        internal_preference + primary_relevance,
        support_relevance + topic_match,
        adjusted_score,
        result.score + original_order / 10000,
    )


def _best_primary_candidate(
    intent: QueryIntent,
    candidates: list[ContextChunk],
) -> ContextChunk | None:
    primary_candidates = [
        candidate for candidate in candidates if _primary_relevance(intent, _payload(candidate)) > 0
    ]
    if not primary_candidates:
        primary_candidates = [
            candidate
            for candidate in candidates
            if intent.prefer_internal
            and _int_payload(candidate.authority_rank) == 1
            and candidate.topic in intent.detected_topics
        ]
    return _best_candidate(primary_candidates)


def _best_support_candidate(
    intent: QueryIntent,
    candidates: list[ContextChunk],
) -> ContextChunk | None:
    support_candidates = [
        candidate
        for candidate in candidates
        if _support_relevance(intent, _payload(candidate)) >= 3.0
    ]
    return _best_candidate(
        support_candidates,
        extra_score=lambda candidate: _support_relevance(intent, _payload(candidate)),
    )


def _should_select_internal_core_before_support(intent: QueryIntent) -> bool:
    return intent.prefer_internal and intent.query_type in {
        "access_request",
        "security_incident",
        "software_request",
    }


def _best_internal_core_candidates(
    intent: QueryIntent,
    candidates: list[ContextChunk],
    selected_chunk_ids: set[str],
) -> list[ContextChunk]:
    internal_candidates = [
        candidate
        for candidate in candidates
        if candidate.chunk_id not in selected_chunk_ids
        and _internal_core_relevance(intent, candidate) > 0
    ]
    internal_candidates.sort(
        key=lambda candidate: (
            _internal_core_relevance(intent, candidate),
            candidate.adjusted_score
            if candidate.adjusted_score is not None
            else candidate.retrieval_score,
            candidate.retrieval_score,
            -candidate.rank,
        ),
        reverse=True,
    )
    return internal_candidates


def _internal_core_relevance(intent: QueryIntent, candidate: ContextChunk) -> float:
    if _int_payload(candidate.authority_rank) != 1:
        return 0.0

    score = _primary_relevance(intent, _payload(candidate))
    if candidate.doc_id in PRIMARY_DOC_IDS_BY_QUERY_TYPE.get(intent.query_type, ()):
        score += 3.0
    if candidate.topic in intent.detected_topics:
        score += 2.0
    if candidate.topic in SUPPORT_TOPICS_BY_QUERY_TYPE.get(intent.query_type, ()):
        score += 1.0
    return score


def _best_candidate(
    candidates: list[ContextChunk],
    extra_score: Any | None = None,
) -> ContextChunk | None:
    if not candidates:
        return None

    def sort_key(candidate: ContextChunk) -> tuple[float, float, float]:
        adjusted_score = (
            candidate.adjusted_score
            if candidate.adjusted_score is not None
            else candidate.retrieval_score
        )
        relevance = float(extra_score(candidate)) if extra_score else 0.0
        return (relevance, adjusted_score, candidate.retrieval_score)

    return max(candidates, key=sort_key)


def _less_relevant_than_selected_support(
    intent: QueryIntent,
    candidate: ContextChunk,
    selected_support_chunk_id: str | None,
    candidates: list[ContextChunk],
) -> bool:
    if selected_support_chunk_id is None:
        return False
    if not _is_public_or_reference(_payload(candidate)):
        return False

    selected_support = next(
        (item for item in candidates if item.chunk_id == selected_support_chunk_id),
        None,
    )
    if selected_support is None:
        return False

    selected_relevance = _support_relevance(intent, _payload(selected_support))
    candidate_relevance = _support_relevance(intent, _payload(candidate))
    if candidate_relevance <= 0:
        return False
    return candidate_relevance < selected_relevance


def _primary_relevance(intent: QueryIntent, payload: dict[str, Any]) -> float:
    doc_id = str(payload.get("doc_id") or "")
    preferred_doc_ids = PRIMARY_DOC_IDS_BY_QUERY_TYPE.get(intent.query_type, ())
    if doc_id in preferred_doc_ids:
        return 2.0
    if (
        intent.prefer_internal
        and _int_payload(payload.get("authority_rank")) == 1
        and str(payload.get("topic") or "") in intent.detected_topics
    ):
        return 1.0
    return 0.0


def _support_relevance(intent: QueryIntent, payload: dict[str, Any]) -> float:
    if not _is_public_or_reference(payload):
        return 0.0

    doc_id = str(payload.get("doc_id") or "")
    topic = str(payload.get("topic") or "")
    relevance = 0.0

    if doc_id in SUPPORT_DOC_IDS_BY_QUERY_TYPE.get(intent.query_type, ()):
        relevance += 4.0
    if topic in intent.detected_topics:
        relevance += 3.0
    if topic in SUPPORT_TOPICS_BY_QUERY_TYPE.get(intent.query_type, ()):
        relevance += 2.0
    if _int_payload(payload.get("authority_rank")) == 2:
        relevance += 1.0

    return relevance


def _is_public_or_reference(payload: dict[str, Any]) -> bool:
    doc_id = str(payload.get("doc_id") or "")
    source_type = str(payload.get("source_type") or "")
    authority_rank = _int_payload(payload.get("authority_rank"))
    return doc_id.startswith("pub_") or source_type.startswith("public") or authority_rank == 2


def _payload(candidate: ContextChunk) -> dict[str, Any]:
    return {
        "doc_id": candidate.doc_id,
        "topic": candidate.topic,
        "source_type": None,
        "authority_rank": candidate.authority_rank,
    }


def _is_low_value_chunk(payload: dict[str, Any]) -> bool:
    section = str(payload.get("section") or "").casefold().strip()
    if section in LOW_VALUE_SECTION_SIGNALS:
        return True
    if any(signal in section for signal in ("table of contents", "references")):
        return True

    beginning = re.sub(r"\s+", " ", str(payload.get("text") or "")[:1800]).casefold()
    if any(signal in beginning for signal in LOW_VALUE_TEXT_SIGNALS):
        return True
    return _mostly_urls(beginning)


def _mostly_urls(text: str) -> bool:
    urls = re.findall(r"https?://\S+", text)
    if len(urls) < 3:
        return False
    url_characters = sum(len(url) for url in urls)
    return url_characters >= max(120, int(len(text) * 0.25))


def _overlaps_selected(candidate: ContextChunk, selected: list[ContextChunk]) -> bool:
    if candidate.page_start is None or candidate.page_end is None:
        return False

    for chunk in selected:
        if chunk.doc_id != candidate.doc_id:
            continue
        if chunk.page_start is None or chunk.page_end is None:
            continue
        if _ranges_overlap(
            candidate.page_start,
            candidate.page_end,
            chunk.page_start,
            chunk.page_end,
        ):
            return True
    return False


def _ranges_overlap(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    return max(start_a, start_b) <= min(end_a, end_b)


def _exclude(
    debug: bool,
    excluded: list[ExcludedChunk],
    result: SearchResult,
    reason: str,
) -> None:
    if not debug:
        return
    payload = result.payload
    excluded.append(
        ExcludedChunk(
            chunk_id=str(payload.get("chunk_id") or ""),
            doc_id=str(payload.get("doc_id") or ""),
            reason=reason,
            rank=result.rank,
            retrieval_score=result.score,
            vector_score=result.vector_score,
            adjusted_score=result.adjusted_score,
        )
    )


def _exclude_candidate(
    debug: bool,
    excluded: list[ExcludedChunk],
    candidate: ContextChunk,
    reason: str,
) -> None:
    if not debug:
        return
    excluded.append(
        ExcludedChunk(
            chunk_id=candidate.chunk_id,
            doc_id=candidate.doc_id,
            reason=reason,
            rank=candidate.rank,
            retrieval_score=candidate.retrieval_score,
            vector_score=candidate.vector_score,
            adjusted_score=candidate.adjusted_score,
        )
    )


def _join_blocks(blocks: list[str]) -> str:
    return "\n\n".join(blocks).strip()


def _page_range(page_start: int | None, page_end: int | None) -> str:
    if page_start is None and page_end is None:
        return "unknown"
    if page_start == page_end:
        return str(page_start)
    return f"{_value(page_start)}-{_value(page_end)}"


def _value(value: Any) -> str:
    if value in (None, ""):
        return "unknown"
    return str(value)


def _int_payload(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 99
