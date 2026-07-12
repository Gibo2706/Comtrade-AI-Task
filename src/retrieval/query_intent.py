from __future__ import annotations

import re

from src.retrieval.models import QueryIntent


PROCEDURAL_PATTERNS = (
    "what should i do",
    "how do i",
    "how to",
    "who approves",
    "request",
    "i clicked",
    "i lost",
    "i need access",
    "i need software",
    "report",
    "escalate",
    "procedure",
    "process",
)

GENERAL_REFERENCE_PATTERNS = (
    "what is",
    "explain",
    "definition",
    "best practice",
    "best practices",
)

SECURITY_INCIDENT_PATTERNS = (
    "clicked link",
    "suspicious link",
    "suspicious site",
    "malware",
    "ransomware",
    "lost laptop",
    "stolen laptop",
    "lost device",
    "stolen device",
    "lost phone",
    "stolen phone",
    "lost mobile",
    "stolen mobile",
    "lost tablet",
    "stolen tablet",
    "company device stolen",
    "work device stolen",
    "lost mfa",
    "lost my mfa",
    "mfa device",
    "credentials",
    "password compromised",
    "suspicious mfa",
    "suspected mfa",
    "unexpected mfa",
    "unrecognized mfa",
    "unrecognised mfa",
    "unsolicited mfa",
    "unexpected authenticator",
    "unrecognized authenticator",
    "data leak",
    "accidental sharing",
)

ACCESS_REQUEST_PATTERNS = (
    "access",
    "admin access",
    "privileged access",
    "production access",
    "repository access",
    "permission",
)

SOFTWARE_REQUEST_PATTERNS = (
    "software",
    "software application",
    "software license",
    "application license",
    "non-standard software",
    "approved software",
    "install software",
    "install application",
    "software installation",
    "application installation",
)

SLA_PATTERNS = (
    "sla",
    "response time",
    "priority",
    "incident priority",
)


def classify_query(query: str) -> QueryIntent:
    normalized = _normalize(query)
    detected_topics: set[str] = set()

    has_general_reference_hint = _contains_any(normalized, GENERAL_REFERENCE_PATTERNS)
    is_procedural = _contains_any(normalized, PROCEDURAL_PATTERNS)
    is_request_or_approval = _contains_any(
        normalized,
        ("request", "approve", "approval", "approves", "who approves", "i need"),
    )

    if _contains_any(
        normalized,
        ("phishing", "clicked link", "suspicious link", "suspicious site"),
    ):
        detected_topics.add("phishing")
    if _contains_any(normalized, ("mfa", "authenticator", "authentication")):
        detected_topics.add("mfa_authentication")
    if _contains_any(normalized, ("confidential", "classified", "classification")):
        detected_topics.add("data_classification")

    # Explicit incident signals take precedence over request vocabulary in mixed
    # queries so safety-critical escalation is not routed as routine access or
    # software fulfillment.
    is_security_incident = _is_security_incident_query(normalized, is_procedural)
    if is_security_incident:
        detected_topics.add("security_escalation")
        if "mfa_authentication" in detected_topics:
            detected_topics.add("it_service_catalog")
        return QueryIntent(
            query_type="security_incident",
            detected_topics=_ordered_topics(detected_topics),
            prefer_internal=True,
            is_procedural=True,
            is_request_or_approval=is_request_or_approval,
            is_incident_or_security_action=True,
        )

    if _is_sla_query(normalized):
        detected_topics.update({"it_service_catalog", "service_desk_sla"})
        return QueryIntent(
            query_type="service_desk_sla",
            detected_topics=_ordered_topics(detected_topics),
            prefer_internal=True,
            is_procedural=True,
            is_request_or_approval=is_request_or_approval,
            is_incident_or_security_action=False,
        )

    if _contains_any(normalized, SOFTWARE_REQUEST_PATTERNS):
        detected_topics.add("software_request")
        return QueryIntent(
            query_type="software_request",
            detected_topics=_ordered_topics(detected_topics),
            prefer_internal=True,
            is_procedural=True,
            is_request_or_approval=True,
            is_incident_or_security_action=False,
        )

    if _contains_any(normalized, ACCESS_REQUEST_PATTERNS):
        detected_topics.update({"access_request", "access_management"})
        return QueryIntent(
            query_type="access_request",
            detected_topics=_ordered_topics(detected_topics),
            prefer_internal=True,
            is_procedural=True,
            is_request_or_approval=True,
            is_incident_or_security_action=False,
        )

    if is_procedural:
        return QueryIntent(
            query_type="internal_procedure",
            detected_topics=_ordered_topics(detected_topics),
            prefer_internal=True,
            is_procedural=True,
            is_request_or_approval=is_request_or_approval,
            is_incident_or_security_action=False,
        )

    if has_general_reference_hint:
        query_type = "policy_reference" if detected_topics else "general_reference"
        return QueryIntent(
            query_type=query_type,
            detected_topics=_ordered_topics(detected_topics),
            prefer_internal=False,
            is_procedural=False,
            is_request_or_approval=False,
            is_incident_or_security_action=False,
        )

    return QueryIntent(
        query_type="general_reference",
        detected_topics=_ordered_topics(detected_topics),
        prefer_internal=False,
        is_procedural=False,
        is_request_or_approval=False,
        is_incident_or_security_action=False,
    )


def _is_security_incident_query(normalized: str, is_procedural: bool) -> bool:
    if _is_lost_or_stolen_device_query(normalized):
        return True
    if _contains_any(normalized, SECURITY_INCIDENT_PATTERNS):
        return True
    return is_procedural and "phishing" in normalized


def _is_lost_or_stolen_device_query(normalized: str) -> bool:
    device_terms = r"(?:company\s+|work\s+)?(?:laptop|device|phone|mobile|tablet)"
    lost_or_stolen = r"(?:lost|stole|stolen)"
    return bool(
        re.search(rf"\b{lost_or_stolen}\b(?:\W+\w+){{0,5}}\W+\b{device_terms}\b", normalized)
        or re.search(
            rf"\b{device_terms}\b(?:\W+\w+){{0,5}}\W+\b(?:was|is|got|has\s+been)?\s*(?:stole|stolen)\b",
            normalized,
        )
    )


def _is_sla_query(normalized: str) -> bool:
    return _contains_any(normalized, SLA_PATTERNS) or bool(re.search(r"\bp[1-4]\b", normalized))


def _contains_any(value: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(pattern)}\b", value) for pattern in patterns)


def _normalize(query: str) -> str:
    lowered = query.casefold()
    return re.sub(r"\s+", " ", lowered).strip()


def _ordered_topics(topics: set[str]) -> tuple[str, ...]:
    preferred_order = (
        "security_escalation",
        "phishing",
        "access_request",
        "access_management",
        "software_request",
        "it_service_catalog",
        "service_desk_sla",
        "mfa_authentication",
        "data_classification",
    )
    return tuple(topic for topic in preferred_order if topic in topics)
