from __future__ import annotations

import re
from dataclasses import dataclass

from src.text_normalization import fold_diacritics, transliterate_serbian_cyrillic


MAX_ALIASES = 10
_SERBIAN_CYRILLIC = re.compile(r"[\u0400-\u04ff]")
_SERBIAN_LATIN_MARKERS = re.compile(
    r"\b(?:kako|sta|treba|imam|izgubio|izgubila|ukraden|ukrali|ukrao|"
    r"slucajno|pristup|zahtev|odobrio|odobrila|lozinka|racunar|poslovni|"
    r"firma|firme|mogu|zelim|softver|podatke|podaci|vreme|gde|koji|moja|"
    r"moj|sumnjiv|poverljiv|osetljiv|podrska|prijavim|instaliram|laptopu|"
    r"telefonu|uredjaju|racunaru|kliknuo|uneo|dobio|radi|prijava|incidentu)\b",
    re.IGNORECASE,
)

@dataclass(frozen=True)
class QueryExpansion:
    original_query: str
    effective_query: str
    detected_language: str
    aliases: tuple[str, ...] = ()

    @property
    def expanded(self) -> bool:
        return bool(self.aliases)


@dataclass(frozen=True)
class _AliasRule:
    pattern: re.Pattern[str]
    aliases: tuple[str, ...]


_ALIAS_RULES = (
    _AliasRule(
        re.compile(
            r"\b(?:izgubio|izgubila|izgubljen|ukraden|ukrali|ukrao)\b|"
            r"\b(?:laptop|racunar|telefon|uredjaj)\b.{0,40}\b(?:nestao|ukraden)\b"
        ),
        ("lost or stolen company device", "security incident reporting"),
    ),
    _AliasRule(
        re.compile(
            r"\b(?:virus|malver|malware|kompromitovan|hakovan|zarazen|"
            r"krekovan|piratsk)\w*\b"
        ),
        ("suspected malware", "security incident containment and escalation"),
    ),
    _AliasRule(
        re.compile(r"\b(?:fising|phishing|sumnjiv)\w*\b.{0,40}\b(?:link|mejl|email)\b|\bkliknu\w*\b.{0,30}\blink\b"),
        ("phishing suspicious link", "clicked phishing link incident"),
    ),
    _AliasRule(
        re.compile(
            r"(?=.*\b(?:mfa|autentifikator|autentikacij)\w*\b)"
            r"(?=.*\b(?:sumnjiv|neocekivan|odobrio|odobrila|pritisnuo)\w*\b)"
        ),
        ("suspicious MFA approval security incident", "security escalation"),
    ),
    _AliasRule(
        re.compile(r"\b(?:mfa|autentifikator|autentikacij)\w*\b"),
        ("MFA authentication", "suspicious MFA approval prompt"),
    ),
    _AliasRule(
        re.compile(r"\b(?:lozink|akreditiv)\w*\b"),
        (
            "credentials password compromised phishing incident",
            "employee security escalation Security Operations",
        ),
    ),
    _AliasRule(
        re.compile(r"\b(?:figma|softver|program|aplikacij|licenc)\w*\b"),
        ("enterprise software request", "software approval business justification"),
    ),
    _AliasRule(
        re.compile(r"\bpristup\w*\b.{0,50}\b(?:produkcij|repozitorij|sistem|admin|log)\w*\b"),
        ("enterprise access request", "access level business justification approval"),
    ),
    _AliasRule(
        re.compile(r"\b(?:p1|p2|p3|p4|prioritet|rok|odziv)\w*\b"),
        ("internal IT service catalog", "service desk SLA", "incident priority response time"),
    ),
    _AliasRule(
        re.compile(
            r"\bslucajn\w*\b.{0,50}\b(?:podel|posla|otkr)\w*\b.{0,50}"
            r"\b(?:osetljiv|poverljiv|podat)\w*\b"
        ),
        (
            "accidental sensitive data sharing",
            "data leak security incident",
            "internal security escalation report Security Operations",
        ),
    ),
    _AliasRule(
        re.compile(r"\b(?:poverljiv|osetljiv|klasifikacij|licni\s+podaci)\w*\b"),
        ("confidential sensitive data classification", "data handling policy"),
    ),
    _AliasRule(
        re.compile(r"\b(?:vpn|korporativn\w*\s+mrez|udaljen\w*\s+pristup)\b"),
        ("VPN remote access", "company network security"),
    ),
    _AliasRule(
        re.compile(r"\b(?:servis\s+desk|service\s+desk|it\s+podrsk|podrsk)\w*\b"),
        ("IT Service Desk support",),
    ),
)


def expand_multilingual_query(query: str) -> QueryExpansion:
    # Preserve the exact contextual-query structure for English and workflow
    # queries. Newlines delimit user-reported evidence and are part of the trust
    # boundary; multilingual expansion must never rewrite them incidentally.
    original = str(query or "").strip()
    if not original or not is_serbian_query(original):
        return QueryExpansion(original, original, "en")

    transliterated = transliterate_serbian_cyrillic(original)
    normalized = fold_diacritics(transliterated).casefold()
    aliases: list[str] = []
    for rule in _ALIAS_RULES:
        if not rule.pattern.search(normalized):
            continue
        for alias in rule.aliases:
            if alias not in aliases:
                aliases.append(alias)
            if len(aliases) >= MAX_ALIASES:
                break
        if len(aliases) >= MAX_ALIASES:
            break

    if not aliases:
        return QueryExpansion(original, original, "sr")
    effective = f"{original}\nEnglish retrieval aliases: {', '.join(aliases)}"
    return QueryExpansion(original, effective, "sr", tuple(aliases))


def is_serbian_query(query: str) -> bool:
    if _SERBIAN_CYRILLIC.search(query):
        return True
    folded = fold_diacritics(query).casefold()
    return bool(_SERBIAN_LATIN_MARKERS.search(folded))
