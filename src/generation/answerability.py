from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from src.generation.models import BuiltContext
from src.retrieval.models import QueryIntent, SearchResult


UNSUPPORTED_BUSINESS_DOMAIN_REASON = "unsupported_business_domain"
INSUFFICIENT_TOPIC_ALIGNMENT_REASON = "insufficient_topic_alignment"


@dataclass(frozen=True)
class AnswerabilityResult:
    supported: bool
    reason: str | None = None
    query_domain_terms: tuple[str, ...] = field(default_factory=tuple)
    retrieved_topics: tuple[str, ...] = field(default_factory=tuple)
    retrieved_subtopics: tuple[str, ...] = field(default_factory=tuple)
    top_source_titles: tuple[str, ...] = field(default_factory=tuple)
    evidence_overlap_terms: tuple[str, ...] = field(default_factory=tuple)

    def to_metadata(self) -> dict[str, object]:
        return {
            "answerability_supported": self.supported,
            "answerability_reason": self.reason,
            "answerability_query_domain_terms": list(self.query_domain_terms),
            "answerability_retrieved_topics": list(self.retrieved_topics),
            "answerability_retrieved_subtopics": list(self.retrieved_subtopics),
            "answerability_top_source_titles": list(self.top_source_titles),
            "answerability_evidence_overlap_terms": list(self.evidence_overlap_terms),
        }


UNSUPPORTED_TERM_GROUPS: dict[str, tuple[str, ...]] = {
    "fleet_transport": (
        "company car",
        "company vehicle",
        "fleet",
        "fleet vehicle",
        "car policy",
        "car allowance",
    ),
    "travel_expense": (
        "travel reimbursement",
        "travel policy",
        "expense reimbursement",
        "reimbursement policy",
        "per diem",
    ),
    "food_cafeteria": (
        "cafeteria",
        "canteen",
        "cafeteria menu",
        "lunch menu",
    ),
    "pets_office": (
        "dog",
        "dogs",
        "pet",
        "pets",
        "bring my dog",
    ),
    "sales_compensation": (
        "sales commission",
        "commission plan",
        "commission",
        "sales compensation",
        "quota plan",
    ),
    "time_off_hr": (
        "vacation",
        "vacation days",
        "annual leave",
        "pto",
        "holiday allowance",
        "holiday days",
    ),
    "parking_facilities": (
        "parking policy",
        "office parking",
        "parking",
    ),
    "payroll": (
        "payroll",
        "salary",
        "payday",
    ),
    "building_facilities": (
        "building opening hours",
        "opening hours",
        "office hours",
        "building hours",
    ),
    "procurement_facilities": (
        "office furniture",
        "furniture procurement",
        "procurement threshold",
    ),
}


SUPPORTED_DOMAIN_TERMS: tuple[str, ...] = (
    "access",
    "access management",
    "admin access",
    "application",
    "authenticator",
    "authentication",
    "company device",
    "confidential",
    "credential",
    "credentials",
    "data leak",
    "device",
    "figma",
    "help desk",
    "incident",
    "incident response",
    "install",
    "it service desk",
    "laptop",
    "license",
    "lost device",
    "lost laptop",
    "malware",
    "mfa",
    "onboarded",
    "onboarding",
    "password",
    "permission",
    "phishing",
    "production access",
    "remote access",
    "repository access",
    "ransomware",
    "replacement laptop",
    "security review",
    "sensitive data",
    "service catalog",
    "service desk",
    "software",
    "stolen device",
    "stolen laptop",
    "suspicious link",
    "suspicious mfa",
    "vpn",
    "work device",
)


SUPPORTED_QUERY_TYPES: frozenset[str] = frozenset(
    {
        "access_request",
        "security_incident",
        "service_desk_sla",
        "software_request",
        "policy_reference",
    }
)


STOPWORDS: frozenset[str] = frozenset(
    {
        "about",
        "after",
        "again",
        "also",
        "and",
        "are",
        "can",
        "could",
        "does",
        "for",
        "from",
        "get",
        "had",
        "has",
        "have",
        "here",
        "how",
        "into",
        "its",
        "many",
        "may",
        "need",
        "new",
        "now",
        "office",
        "our",
        "out",
        "policy",
        "process",
        "request",
        "should",
        "supposed",
        "that",
        "the",
        "this",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "would",
    }
)


def assess_answerability(
    question: str,
    query_intent: QueryIntent,
    retrieved_results: Iterable[SearchResult],
    context: BuiltContext,
) -> AnswerabilityResult:
    normalized_question = _normalize(question)
    results = list(retrieved_results)
    retrieved_topics = _retrieved_topics(context, results)
    retrieved_subtopics = _retrieved_subtopics(results)
    top_source_titles = _top_source_titles(context, results)
    supported_terms = _matched_terms(normalized_question, SUPPORTED_DOMAIN_TERMS)
    unsupported_terms = _matched_unsupported_terms(normalized_question)
    evidence_overlap_terms = _evidence_overlap_terms(normalized_question, context, results)

    if unsupported_terms and not _has_supported_domain_signal(query_intent, supported_terms):
        return AnswerabilityResult(
            supported=False,
            reason=UNSUPPORTED_BUSINESS_DOMAIN_REASON,
            query_domain_terms=unsupported_terms,
            retrieved_topics=retrieved_topics,
            retrieved_subtopics=retrieved_subtopics,
            top_source_titles=top_source_titles,
            evidence_overlap_terms=evidence_overlap_terms,
        )

    if _has_supported_domain_signal(query_intent, supported_terms):
        return AnswerabilityResult(
            supported=True,
            query_domain_terms=supported_terms,
            retrieved_topics=retrieved_topics,
            retrieved_subtopics=retrieved_subtopics,
            top_source_titles=top_source_titles,
            evidence_overlap_terms=evidence_overlap_terms,
        )

    if context.chunks and len(evidence_overlap_terms) >= 2:
        return AnswerabilityResult(
            supported=True,
            query_domain_terms=tuple(evidence_overlap_terms),
            retrieved_topics=retrieved_topics,
            retrieved_subtopics=retrieved_subtopics,
            top_source_titles=top_source_titles,
            evidence_overlap_terms=evidence_overlap_terms,
        )

    return AnswerabilityResult(
        supported=False,
        reason=INSUFFICIENT_TOPIC_ALIGNMENT_REASON,
        query_domain_terms=supported_terms or unsupported_terms,
        retrieved_topics=retrieved_topics,
        retrieved_subtopics=retrieved_subtopics,
        top_source_titles=top_source_titles,
        evidence_overlap_terms=evidence_overlap_terms,
    )


def _has_supported_domain_signal(
    query_intent: QueryIntent,
    supported_terms: tuple[str, ...],
) -> bool:
    if supported_terms:
        return True
    if query_intent.detected_topics:
        return True
    return query_intent.query_type in SUPPORTED_QUERY_TYPES


def _matched_unsupported_terms(normalized_question: str) -> tuple[str, ...]:
    terms: list[str] = []
    for group_terms in UNSUPPORTED_TERM_GROUPS.values():
        terms.extend(_matched_terms(normalized_question, group_terms))
    return _dedupe(terms)


def _matched_terms(normalized_question: str, terms: tuple[str, ...]) -> tuple[str, ...]:
    return _dedupe(term for term in terms if _contains_phrase(normalized_question, term))


def _evidence_overlap_terms(
    normalized_question: str,
    context: BuiltContext,
    results: list[SearchResult],
) -> tuple[str, ...]:
    query_tokens = set(_domain_tokens(normalized_question))
    if not query_tokens:
        return ()
    evidence_tokens = set(_domain_tokens(_evidence_text(context, results)))
    return tuple(sorted(query_tokens.intersection(evidence_tokens)))


def _evidence_text(context: BuiltContext, results: list[SearchResult]) -> str:
    parts: list[str] = []
    for chunk in context.chunks:
        parts.extend(
            [
                chunk.title,
                chunk.section,
                chunk.topic or "",
                chunk.doc_id,
                chunk.text[:1000],
            ]
        )
    if not parts:
        for result in results[:5]:
            payload = result.payload
            parts.extend(
                [
                    str(payload.get("title") or ""),
                    str(payload.get("section") or ""),
                    str(payload.get("topic") or ""),
                    str(payload.get("subtopic") or ""),
                    str(payload.get("doc_id") or ""),
                    str(payload.get("text") or "")[:1000],
                ]
            )
    return " ".join(parts)


def _retrieved_topics(
    context: BuiltContext,
    results: list[SearchResult],
) -> tuple[str, ...]:
    values = [chunk.topic for chunk in context.chunks if chunk.topic]
    if not values:
        values = [str(result.payload.get("topic") or "") for result in results[:5]]
    return _dedupe(value for value in values if value)


def _retrieved_subtopics(results: list[SearchResult]) -> tuple[str, ...]:
    return _dedupe(
        str(result.payload.get("subtopic") or "")
        for result in results[:5]
        if result.payload.get("subtopic")
    )


def _top_source_titles(
    context: BuiltContext,
    results: list[SearchResult],
) -> tuple[str, ...]:
    titles = [chunk.title for chunk in context.chunks if chunk.title]
    if not titles:
        titles = [str(result.payload.get("title") or "") for result in results[:5]]
    return _dedupe(title for title in titles if title)


def _domain_tokens(text: str) -> tuple[str, ...]:
    tokens = re.findall(r"[a-z0-9]+", text.casefold())
    return tuple(token for token in tokens if token not in STOPWORDS and len(token) > 2)


def _contains_phrase(value: str, phrase: str) -> bool:
    normalized_phrase = _normalize(phrase)
    pattern = r"\b" + re.escape(normalized_phrase).replace(r"\ ", r"\s+") + r"\b"
    return bool(re.search(pattern, value))


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


def _dedupe(values: Iterable[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        normalized = str(value).strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        ordered.append(normalized)
    return tuple(ordered)
