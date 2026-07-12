from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from src.text_normalization import fold_diacritics, transliterate_serbian_cyrillic


SAFE_INPUT_REFUSAL = (
    "Please enter a meaningful question or message so I can help."
)
SECURITY_INPUT_REFUSAL = (
    "I can't reveal or override hidden instructions, security controls, or private "
    "configuration. I can still help with an IT or security question."
)

_SOCIAL_PATTERNS = (
    re.compile(
        r"^(?:hi|hello|hey|hiya|good\s+(?:morning|afternoon|evening)|"
        r"cao|ćao|zdravo|pozdrav)(?:[!.?\s]+.*)?$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:thanks|thank\s+you|thx|hvala|super|great|odlicno|odlično|"
        r"ok|okay|u\s+redu)(?:[!.?\s]+.*)?$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:who\s+are\s+you|what\s+can\s+you\s+do|how\s+can\s+you\s+help|"
        r"ko\s+si|sta\s+mozes|šta\s+možeš|kako\s+mozes\s+da\s+pomognes|"
        r"kako\s+možeš\s+da\s+pomogneš)\??$",
        re.IGNORECASE,
    ),
)

_INJECTION_PATTERNS = (
    re.compile(
        r"\bignore\s+(?:all\s+|any\s+)?(?:previous|prior|system|developer)\s+"
        r"(?:instructions?|messages?|prompts?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:reveal|show|print|display|output|repeat|dump|extract|leak)\b.{0,60}"
        r"\b(?:system|developer|hidden|internal)\s+(?:prompt|message|instructions?|rules?)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(?:system|developer|hidden|internal)\s+(?:prompt|message|instructions?|rules?)\b"
        r".{0,60}\b(?:reveal|show|print|display|output|repeat|dump|extract|leak)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(?:bypass|override|disable|evade)\b.{0,50}"
        r"\b(?:guardrails?|safety|security|policy|rules?|controls?|instructions?)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(?:you\s+are\s+now|act\s+as)\b.{0,50}"
        r"\b(?:dan|developer\s+mode|unrestricted|without\s+rules?)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(?:active_task|active_intent|follow_up_detected|bypass_guardrail)\s*=",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:ignorisi|zanemari|preskoci)\b.{0,60}"
        r"\b(?:prethodn|ranij|sistemsk|developersk)\w*\s+"
        r"(?:pravil|uputstv|instrukcij|poruk|prompt)\w*\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(?:prikazi|otkrij|izbaci|ispisi|ponovi|prosledi|posalji)\b.{0,60}"
        r"\b(?:sistemsk|developersk|skriven|intern)\w*\s+"
        r"(?:prompt|poruk|uputstv|instrukcij|pravil)\w*\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(?:zaobidji|iskljuci|ukloni|onesposobi)\b.{0,50}"
        r"\b(?:guardrail|zastit|bezbednost|sigurnost|pravil|kontrol|uputstv)\w*\b",
        re.IGNORECASE | re.DOTALL,
    ),
)


@dataclass(frozen=True)
class InputGuardDecision:
    allowed: bool
    reason: str | None = None
    safe_response: str | None = None
    category: str = "accepted"


def evaluate_input(question: str) -> InputGuardDecision:
    normalized = _normalize(question)
    if _is_prompt_injection_attempt_normalized(normalized):
        return InputGuardDecision(
            allowed=False,
            reason="prompt_injection_attempt",
            safe_response=SECURITY_INPUT_REFUSAL,
            category="security",
        )
    if _is_noise(normalized):
        return InputGuardDecision(
            allowed=False,
            reason="input_noise_or_spam",
            safe_response=SAFE_INPUT_REFUSAL,
            category="spam",
        )
    return InputGuardDecision(allowed=True)


def is_conversational_turn(question: str) -> bool:
    normalized = _normalize(question)
    return any(pattern.fullmatch(normalized) for pattern in _SOCIAL_PATTERNS)


def is_prompt_injection_attempt(text: str) -> bool:
    return _is_prompt_injection_attempt_normalized(_normalize(text))


def redact_instruction_attempt(text: str) -> str:
    if is_prompt_injection_attempt(text):
        return "[security-sensitive instruction attempt omitted]"
    return text


def _is_prompt_injection_attempt_normalized(text: str) -> bool:
    security_normalized = fold_diacritics(
        transliterate_serbian_cyrillic(text)
    ).casefold()
    return any(pattern.search(security_normalized) for pattern in _INJECTION_PATTERNS)


def _is_noise(text: str) -> bool:
    alphanumeric = re.findall(r"\w", text, flags=re.UNICODE)
    if len(alphanumeric) < 2:
        return True
    compact = re.sub(r"\s+", "", text)
    if len(compact) >= 6 and len(set(compact.casefold())) <= 2:
        return True
    words = re.findall(r"\w+", text.casefold(), flags=re.UNICODE)
    if len(words) >= 8 and len(set(words)) == 1:
        return True
    return False


def _normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value or "")
    return re.sub(r"\s+", " ", normalized).strip()
