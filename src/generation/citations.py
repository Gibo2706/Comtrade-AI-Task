from __future__ import annotations

import re
from collections.abc import Iterable

from src.generation.models import Citation, CitationValidationResult


CITATION_MARKER_PATTERN = re.compile(r"\[([0-9]+(?:\s*,\s*[0-9]+)*)\]")
SOURCE_ID_MARKER_PATTERN = re.compile(
    r"\[(?:int|pub)_[A-Za-z0-9_-]+\]",
    re.IGNORECASE,
)


def format_source_line(citation: Citation) -> str:
    return (
        f"[{citation.citation_id}] {citation.title} - pages "
        f"{_page_range(citation.page_start, citation.page_end)} - section "
        f"\"{_value(citation.section)}\" - {_value(citation.source)}"
    )


def format_sources(
    citations: Iterable[Citation],
    empty_message: str = "No sources selected.",
) -> str:
    citation_list = list(citations)
    if not citation_list:
        return f"Sources:\n{empty_message}"
    lines = ["Sources:"]
    lines.extend(format_source_line(citation) for citation in citation_list)
    return "\n".join(lines)


def extract_citation_marker_ids(answer_text: str) -> tuple[int, ...]:
    ordered_ids: list[int] = []
    seen_ids: set[int] = set()

    for match in CITATION_MARKER_PATTERN.finditer(answer_text):
        for citation_id in _marker_ids(match.group(1)):
            if citation_id in seen_ids:
                continue
            ordered_ids.append(citation_id)
            seen_ids.add(citation_id)

    return tuple(ordered_ids)


def select_citations_by_ids(
    citations: Iterable[Citation],
    citation_ids: Iterable[int],
) -> tuple[Citation, ...]:
    citation_by_id = {citation.citation_id: citation for citation in citations}
    return tuple(
        citation_by_id[citation_id]
        for citation_id in citation_ids
        if citation_id in citation_by_id
    )


def validate_citation_markers(
    answer_text: str,
    citations: Iterable[Citation],
    require_citations: bool = True,
) -> CitationValidationResult:
    valid_ids = {citation.citation_id for citation in citations}
    removed_source_id_markers = SOURCE_ID_MARKER_PATTERN.findall(answer_text)
    answer_text = SOURCE_ID_MARKER_PATTERN.sub("", answer_text)
    used_ids: list[int] = []
    seen_used_ids: set[int] = set()
    invalid_ids: list[int] = []

    def replace_invalid_marker(match: re.Match[str]) -> str:
        marker_valid_ids: list[int] = []
        for citation_id in _marker_ids(match.group(1)):
            if citation_id in valid_ids:
                marker_valid_ids.append(citation_id)
                if citation_id not in seen_used_ids:
                    used_ids.append(citation_id)
                    seen_used_ids.add(citation_id)
            else:
                invalid_ids.append(citation_id)
        if not marker_valid_ids:
            return ""
        deduped_marker_ids = tuple(dict.fromkeys(marker_valid_ids))
        if len(deduped_marker_ids) == 1:
            return f"[{deduped_marker_ids[0]}]"
        return "[" + ", ".join(str(citation_id) for citation_id in deduped_marker_ids) + "]"

    cleaned = CITATION_MARKER_PATTERN.sub(replace_invalid_marker, answer_text).strip()
    cleaned = _cleanup_marker_spacing(cleaned)

    warnings: list[str] = []
    if removed_source_id_markers:
        warnings.append("Removed internal source identifier markers from the answer.")
    if invalid_ids:
        warnings.append(
            "Removed citation markers that did not match selected context: "
            + ", ".join(str(citation_id) for citation_id in sorted(set(invalid_ids)))
        )
    if require_citations and not used_ids and _looks_like_factual_answer(cleaned):
        warnings.append("Answer contains no valid citation markers.")

    failed = bool(invalid_ids and not used_ids and _looks_like_factual_answer(cleaned))
    failed = failed or len(invalid_ids) > 3

    return CitationValidationResult(
        answer_text=cleaned,
        used_citation_ids=tuple(used_ids),
        invalid_citation_ids=tuple(sorted(set(invalid_ids))),
        warnings=tuple(warnings),
        failed=failed,
    )


def _marker_ids(marker_body: str) -> tuple[int, ...]:
    return tuple(int(value) for value in re.findall(r"\d+", marker_body))


def _cleanup_marker_spacing(text: str) -> str:
    lines = [re.sub(r"[ \t]{2,}", " ", line).rstrip() for line in text.splitlines()]
    return "\n".join(lines).strip()


def _looks_like_factual_answer(text: str) -> bool:
    normalized = text.casefold().strip()
    if not normalized:
        return False
    insufficient_phrases = (
        "not enough information",
        "insufficient information",
        "cannot answer",
        "can't answer",
        "do not have enough information",
        "don't have enough information",
    )
    if any(phrase in normalized for phrase in insufficient_phrases):
        return False
    return len(normalized) >= 20


def _page_range(page_start: int | None, page_end: int | None) -> str:
    if page_start is None and page_end is None:
        return "unknown"
    if page_start == page_end:
        return str(page_start)
    return f"{_value(page_start)}-{_value(page_end)}"


def _value(value: object) -> str:
    if value in (None, ""):
        return "unknown"
    return str(value)
