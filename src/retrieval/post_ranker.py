from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from src.retrieval.models import QueryIntent, SearchResult


INTERNAL_DOCUMENT_TITLES = {
    "Internal Security Escalation Matrix",
    "Internal IT Service Catalog",
    "Internal Software Request Process",
    "Internal Access Request Process",
}

QUERY_TYPE_DOC_BOOSTS = {
    "security_incident": {
        "int_internal_security_escalation_matrix",
        "int_internal_it_service_catalog",
    },
    "access_request": {"int_internal_access_request_process"},
    "software_request": {"int_internal_software_request_process"},
    "service_desk_sla": {"int_internal_it_service_catalog"},
}

FRONT_MATTER_SIGNALS = (
    "table of contents",
    "disclaimer",
    "this publication is available free of charge",
    "copyright",
    "revision history",
    "document history",
)

RESOURCE_SIGNALS = (
    "resources",
    "references",
    "additional resources",
)

OFFICIAL_SUPPORT_TOPICS = {
    "phishing",
    "security_escalation",
    "incident_response",
    "ransomware",
    "mfa_authentication",
    "data_classification",
    "access_management",
}

STRONG_BOOST_SCORE_WINDOW = 0.12


def post_rank_results(
    query: str,
    intent: QueryIntent,
    results: Iterable[SearchResult],
) -> list[SearchResult]:
    candidates = list(results)
    if not candidates:
        return []

    # `SearchResult.score` is the base-stage score: vector similarity in vector
    # mode, normalized BM25 ranking score in lexical mode, or normalized RRF in
    # hybrid mode. It must not be described as a vector similarity here.
    top_retrieval_score = max(result.score for result in candidates)
    adjusted = [
        _score_result(
            query=query,
            intent=intent,
            result=result,
            top_retrieval_score=top_retrieval_score,
        )
        for result in candidates
    ]
    adjusted.sort(
        key=lambda result: (
            result.adjusted_score if result.adjusted_score is not None else result.score,
            result.score,
            -(result.candidate_rank or result.rank),
        ),
        reverse=True,
    )

    return [
        SearchResult(
            rank=index,
            score=result.score,
            adjusted_score=result.adjusted_score,
            payload=result.payload,
            ranking_reasons=result.ranking_reasons,
            ranking_adjustments=result.ranking_adjustments,
            candidate_rank=result.candidate_rank,
            retrieval_source=result.retrieval_source,
            retrieval_sources=result.retrieval_sources,
            vector_score=result.vector_score,
            lexical_score=result.lexical_score,
            rrf_score=result.rrf_score,
        )
        for index, result in enumerate(adjusted, start=1)
    ]


def _score_result(
    query: str,
    intent: QueryIntent,
    result: SearchResult,
    top_retrieval_score: float,
) -> SearchResult:
    payload = result.payload
    adjusted_score = result.score
    reasons: list[str] = []
    adjustments: dict[str, float] = {}
    in_strong_boost_window = result.score >= top_retrieval_score - STRONG_BOOST_SCORE_WINDOW

    _add_intent_reasons(intent, reasons)

    authority_rank = _int_payload(payload.get("authority_rank"))
    if intent.prefer_internal and authority_rank == 1 and in_strong_boost_window:
        adjusted_score += _record(adjustments, "internal_procedure_boost", 0.06)
        reasons.append("internal_procedure_boost")

    if _is_official_supporting_context(intent, payload, authority_rank):
        adjusted_score += _record(adjustments, "official_guidance_supporting_boost", 0.01)
        reasons.append("official_guidance_supporting_boost")

    if intent.is_procedural and authority_rank >= 3:
        adjusted_score += _record(adjustments, "authority_penalty", -0.02)
        reasons.append("authority_penalty")

    if _topic_matches(intent, payload):
        adjusted_score += _record(adjustments, "topic_match_boost", 0.03)
        reasons.append("topic_match_boost")

    if (
        intent.is_procedural
        and _is_internal_document_title(payload)
        and in_strong_boost_window
    ):
        adjusted_score += _record(adjustments, "internal_document_title_boost", 0.02)
        reasons.append("internal_document_title_boost")

    if _is_preferred_internal_doc(intent, payload) and in_strong_boost_window:
        adjusted_score += _record(adjustments, "target_internal_document_boost", 0.025)
        reasons.append("target_internal_document_boost")

    if _is_table_of_contents(payload):
        adjusted_score += _record(adjustments, "table_of_contents_penalty", -0.12)
        reasons.append("table_of_contents_penalty")
    elif _is_front_matter(payload):
        adjusted_score += _record(adjustments, "front_matter_penalty", -0.08)
        reasons.append("front_matter_penalty")

    if _is_resource_or_reference_list(payload):
        adjusted_score += _record(adjustments, "resource_list_penalty", -0.05)
        reasons.append("resource_list_penalty")

    return SearchResult(
        rank=result.rank,
        score=result.score,
        adjusted_score=round(adjusted_score, 6),
        payload=payload,
        ranking_reasons=tuple(dict.fromkeys(reasons)),
        ranking_adjustments=adjustments,
        candidate_rank=result.candidate_rank or result.rank,
        retrieval_source=result.retrieval_source,
        retrieval_sources=result.retrieval_sources,
        vector_score=result.vector_score,
        lexical_score=result.lexical_score,
        rrf_score=result.rrf_score,
    )


def _add_intent_reasons(intent: QueryIntent, reasons: list[str]) -> None:
    if intent.query_type == "security_incident":
        reasons.append("security_incident_intent")
    elif intent.query_type != "general_reference":
        reasons.append(f"{intent.query_type}_intent")


def _is_official_supporting_context(
    intent: QueryIntent,
    payload: dict[str, Any],
    authority_rank: int,
) -> bool:
    if authority_rank != 2:
        return False
    payload_topic = str(payload.get("topic") or "")
    if intent.query_type == "service_desk_sla":
        return payload_topic in intent.detected_topics
    return (
        intent.is_incident_or_security_action
        or intent.query_type in {"policy_reference", "general_reference"}
        or payload_topic in OFFICIAL_SUPPORT_TOPICS
    )


def _topic_matches(intent: QueryIntent, payload: dict[str, Any]) -> bool:
    payload_topic = str(payload.get("topic") or "")
    return payload_topic in intent.detected_topics


def _is_internal_document_title(payload: dict[str, Any]) -> bool:
    return str(payload.get("title") or "") in INTERNAL_DOCUMENT_TITLES


def _is_preferred_internal_doc(intent: QueryIntent, payload: dict[str, Any]) -> bool:
    preferred_doc_ids = QUERY_TYPE_DOC_BOOSTS.get(intent.query_type, set())
    return str(payload.get("doc_id") or "") in preferred_doc_ids


def _is_table_of_contents(payload: dict[str, Any]) -> bool:
    beginning = _payload_beginning(payload)
    section = str(payload.get("section") or "").casefold()
    return "table of contents" in beginning or section == "table of contents"


def _is_front_matter(payload: dict[str, Any]) -> bool:
    beginning = _payload_beginning(payload)
    if any(signal in beginning for signal in FRONT_MATTER_SIGNALS):
        return True
    return _mostly_urls(beginning)


def _is_resource_or_reference_list(payload: dict[str, Any]) -> bool:
    section = str(payload.get("section") or "").casefold()
    beginning = _payload_beginning(payload)
    if any(signal == section or signal in section for signal in RESOURCE_SIGNALS):
        return True
    return any(signal in beginning[:600] for signal in RESOURCE_SIGNALS) and _mostly_urls(beginning)


def _mostly_urls(text: str) -> bool:
    urls = re.findall(r"https?://\S+", text)
    if len(urls) < 3:
        return False
    url_characters = sum(len(url) for url in urls)
    return url_characters >= max(120, int(len(text) * 0.25))


def _payload_beginning(payload: dict[str, Any], length: int = 1600) -> str:
    text = str(payload.get("text") or "")
    return re.sub(r"\s+", " ", text[:length]).casefold().strip()


def _int_payload(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 99


def _record(adjustments: dict[str, float], reason: str, value: float) -> float:
    adjustments[reason] = round(adjustments.get(reason, 0.0) + value, 6)
    return value
