from __future__ import annotations

import re
from collections import Counter

from .models import PageText


def clean_pages(pages: list[PageText]) -> list[PageText]:
    repeated_lines = _find_repeated_header_footer_lines(pages)
    for page in pages:
        page.cleaned_text = clean_text(page.raw_text, repeated_lines)
    return pages


def clean_text(text: str, repeated_lines: set[str] | None = None) -> str:
    repeated_lines = repeated_lines or set()
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)

    raw_lines = [_normalize_line(line) for line in text.split("\n")]
    lines = [line for line in raw_lines if line not in repeated_lines]

    paragraphs: list[str] = []
    current = ""

    for line in lines:
        if not line:
            if current:
                paragraphs.append(current.strip())
                current = ""
            continue

        if _starts_structured_line(line):
            if current:
                paragraphs.append(current.strip())
            current = line
            continue

        if not current:
            current = line
            continue

        if _should_join_lines(current, line):
            current = f"{current} {line}"
        else:
            paragraphs.append(current.strip())
            current = line

    if current:
        paragraphs.append(current.strip())

    cleaned = "\n\n".join(paragraph for paragraph in paragraphs if paragraph)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _normalize_line(line: str) -> str:
    line = re.sub(r"[ \t]+", " ", line)
    return line.strip()


def _starts_structured_line(line: str) -> bool:
    return bool(
        re.match(r"^([*+-]|\u2022)\s+", line)
        or re.match(r"^\d+[\.)]\s+", line)
        or re.match(r"^[A-Za-z]\)\s+", line)
        or re.match(r"^(\|.+\|)$", line)
    )


def _should_join_lines(previous: str, current: str) -> bool:
    if _starts_structured_line(current):
        return False
    if re.match(r"^([A-Z][A-Za-z0-9,/&() -]{2,80}:?)$", current) and len(current.split()) <= 9:
        return False
    if previous.endswith((".", "!", "?", ":", ";")):
        return False
    return True


def _find_repeated_header_footer_lines(pages: list[PageText]) -> set[str]:
    candidates: Counter[str] = Counter()
    for page in pages:
        lines = [_normalize_line(line) for line in page.raw_text.splitlines()]
        lines = [line for line in lines if line and len(line) <= 120]
        for line in lines[:2] + lines[-2:]:
            if not _looks_like_meaningful_singleton(line):
                candidates[line] += 1

    if len(pages) < 3:
        return set()

    threshold = max(3, int(len(pages) * 0.25))
    return {line for line, count in candidates.items() if count >= threshold}


def _looks_like_meaningful_singleton(line: str) -> bool:
    if re.match(r"^\d+$", line):
        return False
    if re.match(r"^page\s+\d+", line, re.IGNORECASE):
        return False
    return len(line.split()) > 10
