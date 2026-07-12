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
    raw_question_domain_terms: tuple[str, ...] = field(default_factory=tuple)
    contextual_query_domain_terms: tuple[str, ...] = field(default_factory=tuple)
    unsupported_domain_terms: tuple[str, ...] = field(default_factory=tuple)
    retrieved_topics: tuple[str, ...] = field(default_factory=tuple)
    retrieved_subtopics: tuple[str, ...] = field(default_factory=tuple)
    top_source_titles: tuple[str, ...] = field(default_factory=tuple)
    evidence_overlap_terms: tuple[str, ...] = field(default_factory=tuple)
    aligned_topics: tuple[str, ...] = field(default_factory=tuple)
    evidence_authority_ranks: tuple[int, ...] = field(default_factory=tuple)
    decision_signals: tuple[str, ...] = field(default_factory=tuple)
    dialogue_refusal_reason: str | None = None

    def to_metadata(self) -> dict[str, object]:
        return {
            "answerability_supported": self.supported,
            "answerability_reason": self.reason,
            "answerability_query_domain_terms": list(self.query_domain_terms),
            "answerability_raw_question_domain_terms": list(
                self.raw_question_domain_terms
            ),
            "answerability_contextual_query_domain_terms": list(
                self.contextual_query_domain_terms
            ),
            "answerability_unsupported_domain_terms": list(
                self.unsupported_domain_terms
            ),
            "answerability_retrieved_topics": list(self.retrieved_topics),
            "answerability_retrieved_subtopics": list(self.retrieved_subtopics),
            "answerability_top_source_titles": list(self.top_source_titles),
            "answerability_evidence_overlap_terms": list(self.evidence_overlap_terms),
            "answerability_aligned_topics": list(self.aligned_topics),
            "answerability_evidence_authority_ranks": list(self.evidence_authority_ranks),
            "answerability_decision_signals": list(self.decision_signals),
            "answerability_dialogue_refusal_reason": self.dialogue_refusal_reason,
        }


# These phrases are supplementary negative signals. Unknown questions still fail
# when no supported-domain topic aligns with retrieved evidence.
UNSUPPORTED_TERM_GROUPS: dict[str, tuple[str, ...]] = {
    "fleet_transport": (
        "company car",
        "company vehicle",
        "fleet vehicle",
        "car allowance",
    ),
    "travel_expense": (
        "travel reimbursement",
        "expense reimbursement",
        "reimbursement",
        "per diem",
    ),
    "food_facilities": ("cafeteria", "canteen", "lunch menu"),
    "pets_office": ("bring my dog", "bring a dog", "office pet", "pets at work"),
    "compensation_benefits": (
        "sales commission",
        "commission plan",
    ),
    "time_off_hr": (
        "vacation days",
        "annual leave",
        "holiday allowance",
    ),
    "workplace_facilities": (
        "parking policy",
        "office parking",
        "building opening hours",
        "building hours",
    ),
    "payroll": ("payroll", "payday", "salary payment"),
    "procurement": (
        "office furniture",
        "furniture procurement",
        "procurement threshold",
    ),
}


SUPPORTED_TERM_TOPICS: dict[str, tuple[str, ...]] = {
    "phishing": ("phishing", "security_escalation"),
    "suspicious link": ("phishing", "security_escalation"),
    "suspicious site": ("phishing", "security_escalation"),
    "credentials": ("security_escalation", "mfa_authentication"),
    "work password": ("security_escalation", "mfa_authentication"),
    "company password": ("security_escalation", "mfa_authentication"),
    "compromised password": ("security_escalation", "mfa_authentication"),
    "malware": ("security_escalation", "incident_response"),
    "ransomware": ("ransomware", "incident_response", "security_escalation"),
    "incident response": ("incident_response", "security_escalation"),
    "lost laptop": ("security_escalation", "remote_access_vpn_byod"),
    "stolen laptop": ("security_escalation", "remote_access_vpn_byod"),
    "lost device": ("security_escalation", "remote_access_vpn_byod"),
    "stolen device": ("security_escalation", "remote_access_vpn_byod"),
    "company tablet": ("security_escalation", "remote_access_vpn_byod"),
    "lost phone": ("security_escalation", "mfa_authentication"),
    "stolen phone": ("security_escalation", "mfa_authentication"),
    "lost tablet": ("security_escalation", "remote_access_vpn_byod"),
    "stolen tablet": ("security_escalation", "remote_access_vpn_byod"),
    "mfa": ("mfa_authentication", "it_service_catalog", "security_escalation"),
    "authenticator": ("mfa_authentication", "it_service_catalog"),
    "security key": ("mfa_authentication", "it_service_catalog"),
    "software": ("software_request",),
    "figma": ("software_request",),
    "software license": ("software_request",),
    "install software": ("software_request",),
    "install application": ("software_request",),
    "software installation": ("software_request",),
    "application installation": ("software_request",),
    "admin access": ("access_request", "access_management"),
    "production access": ("access_request", "access_management"),
    "repository access": ("access_request", "access_management"),
    "permissions": ("access_request", "access_management"),
    "permission": ("access_request", "access_management"),
    "access management": ("access_request", "access_management"),
    "no longer needs access": ("access_request", "access_management"),
    "service desk": ("it_service_catalog", "service_desk_sla"),
    "p1": ("it_service_catalog", "service_desk_sla"),
    "p2": ("it_service_catalog", "service_desk_sla"),
    "replacement laptop": ("it_service_catalog",),
    "confidential": ("data_classification", "security_escalation"),
    "sensitive data": ("data_classification", "security_escalation"),
    "data classification": ("data_classification",),
    "vpn": ("remote_access_vpn_byod", "it_service_catalog"),
    "remote access": ("remote_access_vpn_byod", "it_service_catalog"),
    "remote work": ("remote_access_vpn_byod",),
    "onboarding": ("it_onboarding",),
    "onboarded": ("it_onboarding",),
    "new employee": ("it_onboarding",),
    "new starter": ("it_onboarding",),
}

GENERIC_EVIDENCE_TOKENS = frozenset(
    {
        "access",
        "application",
        "approval",
        "available",
        "company",
        "employee",
        "information",
        "policy",
        "process",
        "request",
        "required",
        "service",
        "support",
        "work",
    }
)

STOPWORDS = frozenset(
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
        "our",
        "out",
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
    *,
    raw_question: str | None = None,
    contextual_question: str | None = None,
    dialogue_context: dict[str, object] | None = None,
) -> AnswerabilityResult:
    dialogue = dialogue_context or {}
    normalized_raw_question = _normalize(raw_question or question)
    normalized_contextual_question = _normalize(contextual_question or question)
    normalized_domain_check_question = _normalize(
        str(dialogue.get("domain_check_question") or normalized_raw_question)
    )
    results = list(retrieved_results)
    retrieved_topics = _retrieved_topics(context, results)
    retrieved_subtopics = _retrieved_subtopics(results)
    top_source_titles = _top_source_titles(context, results)
    supported_terms = _matched_terms(
        normalized_contextual_question,
        tuple(SUPPORTED_TERM_TOPICS),
    )
    raw_supported_terms = _matched_terms(
        normalized_domain_check_question,
        tuple(SUPPORTED_TERM_TOPICS),
    )
    unsupported_terms = _matched_unsupported_terms(normalized_domain_check_question)
    expected_topics = _expected_topics(query_intent, supported_terms)
    selected_topics = _selected_evidence_topics(context, results)
    aligned_topics = tuple(
        topic for topic in expected_topics if topic in set(selected_topics)
    )
    evidence_overlap_terms = _evidence_overlap_terms(
        normalized_contextual_question,
        context,
        results,
    )
    authority_ranks = _authority_ranks(context, results)
    dialogue_refusal_reason = _dialogue_refusal_reason(dialogue)
    base = {
        "query_domain_terms": _dedupe((*supported_terms, *unsupported_terms)),
        "raw_question_domain_terms": _dedupe(
            (*raw_supported_terms, *unsupported_terms)
        ),
        "contextual_query_domain_terms": supported_terms,
        "unsupported_domain_terms": unsupported_terms,
        "retrieved_topics": retrieved_topics,
        "retrieved_subtopics": retrieved_subtopics,
        "top_source_titles": top_source_titles,
        "evidence_overlap_terms": evidence_overlap_terms,
        "aligned_topics": aligned_topics,
        "evidence_authority_ranks": authority_ranks,
        "dialogue_refusal_reason": dialogue_refusal_reason,
    }

    if dialogue_refusal_reason or unsupported_terms:
        refusal_signal = (
            f"dialogue_{dialogue_refusal_reason}"
            if dialogue_refusal_reason
            else "explicit_unsupported_domain_signal"
        )
        return AnswerabilityResult(
            supported=False,
            reason=UNSUPPORTED_BUSINESS_DOMAIN_REASON,
            decision_signals=(refusal_signal,),
            **base,
        )

    if not context.chunks or not results:
        return AnswerabilityResult(
            supported=False,
            reason=INSUFFICIENT_TOPIC_ALIGNMENT_REASON,
            decision_signals=("no_retrieved_evidence",),
            **base,
        )

    decision_signals: list[str] = []
    if supported_terms:
        decision_signals.append("supported_domain_term")
    if aligned_topics:
        decision_signals.append("retrieved_topic_alignment")
    if len(evidence_overlap_terms) >= 2:
        decision_signals.append("meaningful_evidence_overlap")
    if authority_ranks and min(authority_ranks) <= 2:
        decision_signals.append("authoritative_source_evidence")

    supported_scope = _supported_scope_is_valid(
        normalized_contextual_question,
        supported_terms,
    )
    has_supported_signal = bool(supported_terms and supported_scope) or bool(
        query_intent.detected_topics and len(evidence_overlap_terms) >= 2
    )
    has_evidence_alignment = bool(aligned_topics or len(evidence_overlap_terms) >= 2)
    has_authoritative_evidence = bool(authority_ranks and min(authority_ranks) <= 3)
    if has_supported_signal and has_evidence_alignment and has_authoritative_evidence:
        return AnswerabilityResult(
            supported=True,
            decision_signals=tuple(decision_signals),
            **base,
        )

    return AnswerabilityResult(
        supported=False,
        reason=INSUFFICIENT_TOPIC_ALIGNMENT_REASON,
        decision_signals=tuple(decision_signals or ["no_supported_domain_evidence"]),
        **base,
    )


def _supported_scope_is_valid(
    normalized_question: str, supported_terms: tuple[str, ...]
) -> bool:
    if "incident response" in supported_terms:
        conflicting_scope_signals = (
            "workplace injury",
            "physical injury",
            "occupational safety",
            "medical incident",
            "hr incident",
            "customer service incident",
        )
        if any(
            signal in normalized_question for signal in conflicting_scope_signals
        ):
            return False

    onboarding_terms = {"onboarding", "onboarded", "new employee", "new starter"}
    if not onboarding_terms.intersection(supported_terms):
        return True
    employee_scope_signals = (
        "do i",
        "employee",
        "new hire",
        "new starter",
        "first day",
        "it account",
        "equipment",
        "onboarded",
    )
    return any(signal in normalized_question for signal in employee_scope_signals)


def _expected_topics(
    query_intent: QueryIntent, supported_terms: tuple[str, ...]
) -> tuple[str, ...]:
    topics: list[str] = list(query_intent.detected_topics)
    for term in supported_terms:
        topics.extend(SUPPORTED_TERM_TOPICS.get(term, ()))
    return _dedupe(topics)


def _matched_unsupported_terms(normalized_question: str) -> tuple[str, ...]:
    terms: list[str] = []
    for group_terms in UNSUPPORTED_TERM_GROUPS.values():
        terms.extend(_matched_terms(normalized_question, group_terms))
    return _dedupe(terms)


def _dialogue_refusal_reason(dialogue_context: dict[str, object]) -> str | None:
    if str(dialogue_context.get("dialogue_outcome") or "") != "unsupported_refusal":
        return None
    reason = re.sub(
        r"[^a-z0-9_]+",
        "_",
        str(dialogue_context.get("refusal_reason") or "dialogue_refusal").casefold(),
    ).strip("_")
    return reason[:100] or "dialogue_refusal"


def _matched_terms(normalized_question: str, terms: tuple[str, ...]) -> tuple[str, ...]:
    return _dedupe(term for term in terms if _contains_phrase(normalized_question, term))


def _evidence_overlap_terms(
    normalized_question: str,
    context: BuiltContext,
    results: list[SearchResult],
) -> tuple[str, ...]:
    query_tokens = set(_domain_tokens(normalized_question)) - GENERIC_EVIDENCE_TOKENS
    if not query_tokens:
        return ()
    evidence_tokens = set(_domain_tokens(_evidence_text(context, results)))
    return tuple(sorted(query_tokens.intersection(evidence_tokens)))


def _evidence_text(context: BuiltContext, results: list[SearchResult]) -> str:
    parts: list[str] = []
    for chunk in context.chunks:
        parts.extend([chunk.title, chunk.section, chunk.topic or "", chunk.doc_id, chunk.text[:1000]])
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
    context: BuiltContext, results: list[SearchResult]
) -> tuple[str, ...]:
    values = [chunk.topic for chunk in context.chunks if chunk.topic]
    values.extend(str(result.payload.get("topic") or "") for result in results[:5])
    return _dedupe(value for value in values if value)


def _selected_evidence_topics(
    context: BuiltContext,
    results: list[SearchResult],
) -> tuple[str, ...]:
    context_topics = _dedupe(chunk.topic for chunk in context.chunks if chunk.topic)
    if context_topics:
        return context_topics
    return _dedupe(
        str(result.payload.get("topic") or "")
        for result in results[:5]
        if result.payload.get("topic")
    )


def _retrieved_subtopics(results: list[SearchResult]) -> tuple[str, ...]:
    return _dedupe(
        str(result.payload.get("subtopic") or "")
        for result in results[:5]
        if result.payload.get("subtopic")
    )


def _top_source_titles(
    context: BuiltContext, results: list[SearchResult]
) -> tuple[str, ...]:
    titles = [chunk.title for chunk in context.chunks if chunk.title]
    titles.extend(str(result.payload.get("title") or "") for result in results[:5])
    return _dedupe(title for title in titles if title)


def _authority_ranks(
    context: BuiltContext, results: list[SearchResult]
) -> tuple[int, ...]:
    values = [chunk.authority_rank for chunk in context.chunks if chunk.authority_rank is not None]
    if not values:
        values = [_int_or_default(result.payload.get("authority_rank"), 99) for result in results[:5]]
    return tuple(sorted(set(value for value in values if value < 99)))


def _domain_tokens(text: str) -> tuple[str, ...]:
    tokens = re.findall(r"[a-z0-9]+", text.casefold())
    return tuple(token for token in tokens if token not in STOPWORDS and len(token) > 2)


def _contains_phrase(value: str, phrase: str) -> bool:
    normalized_phrase = _normalize(phrase)
    pattern = r"\b" + re.escape(normalized_phrase).replace(r"\ ", r"\s+") + r"\b"
    return bool(re.search(pattern, value))


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


def _int_or_default(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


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
