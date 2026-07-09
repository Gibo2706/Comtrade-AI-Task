from __future__ import annotations

import re


_PROTECTED_PATTERN = re.compile(
    r"https?://\S+"
    r"|(?<!\w)(?:\.{0,2}/|/)?[A-Za-z0-9_.-]+/(?:[A-Za-z0-9_.-]+/)*"
    r"[A-Za-z0-9_.-]+\.(?:py|md|pdf|jsonl?|txt|sqlite|ya?ml|toml|env)"
    r"(?=$|[\s,;:]|\.[A-Z]|\.$)"
    r"|\[[0-9]+(?:\]\[[0-9]+)*\]"
    r"|\[[0-9]+(?:\s*,\s*[0-9]+)+\]"
)

_COMMON_ARTIFACTS = (
    (re.compile(r"\bticketor\b"), "ticket or"),
    (re.compile(r"\bnotapprove\b"), "not approve"),
    (re.compile(r"\blinkclicked\b"), "link clicked"),
    (re.compile(r"\bstopusing\b"), "stop using"),
)


def clean_generated_answer(text: str) -> str:
    """Conservatively clean answer-only PDF extraction artifacts."""
    if not text:
        return text

    lines = [_clean_line(line) for line in text.splitlines()]
    return "\n".join(lines).strip()


def _clean_line(line: str) -> str:
    stripped = line.strip()
    if _looks_like_structured_line(stripped):
        return line.rstrip()

    protected_line, replacements = _protect_fragments(line)
    cleaned = protected_line
    for pattern, replacement in _COMMON_ARTIFACTS:
        cleaned = pattern.sub(replacement, cleaned)
    cleaned = re.sub(r"([.!?])(?=[A-Z])", r"\1 ", cleaned)
    cleaned = re.sub(r",(?=[A-Za-z])", ", ", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).rstrip()
    return _restore_fragments(cleaned, replacements)


def _looks_like_structured_line(line: str) -> bool:
    if not line:
        return False
    if line.startswith(("{", "}", '"')) or line.endswith(("},", "],")):
        return True
    if re.search(r'"[A-Za-z0-9_ -]+"\s*:', line):
        return True
    if re.search(r"\b(?:chunk_id|doc_id)\b", line):
        return True
    return False


def _protect_fragments(text: str) -> tuple[str, dict[str, str]]:
    replacements: dict[str, str] = {}

    def replace(match: re.Match[str]) -> str:
        token = f"__CLEANUP_PROTECTED_{len(replacements)}__"
        replacements[token] = match.group(0)
        return token

    return _PROTECTED_PATTERN.sub(replace, text), replacements


def _restore_fragments(text: str, replacements: dict[str, str]) -> str:
    restored = text
    for token, value in replacements.items():
        restored = restored.replace(token, value)
    return restored
