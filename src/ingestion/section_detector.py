from __future__ import annotations

import re

from .models import DocumentMetadata, PageText


UNKNOWN_SECTION = "Unknown section"


def annotate_sections(document: DocumentMetadata, pages: list[PageText]) -> list[PageText]:
    section_stack: list[str] = []

    for page in pages:
        heading = first_heading(page.cleaned_text)
        if heading:
            section_stack = _update_section_stack(section_stack, heading)

        if section_stack:
            page.section = section_stack[-1]
            page.section_path = [document.title, *section_stack]
        else:
            page.section = UNKNOWN_SECTION
            page.section_path = [document.title, UNKNOWN_SECTION]

    return pages


def first_heading(text: str) -> str | None:
    for line in text.splitlines():
        candidate = line.strip()
        if not candidate or len(candidate) > 120:
            continue
        if _is_heading(candidate):
            return _normalize_heading(candidate)
    return None


def best_section_for_text(default_section: str, default_path: list[str], text: str) -> tuple[str, list[str]]:
    heading = first_heading(text)
    if heading:
        if default_path:
            return heading, [default_path[0], heading]
        return heading, [heading]
    return default_section, default_path


def _is_heading(line: str) -> bool:
    if re.match(r"^#{1,6}\s+\S+", line):
        return True
    if re.match(r"^\d+(\.\d+)*\.?\s+[A-Z][A-Za-z0-9,/&() -]{2,}$", line):
        return True
    if re.match(r"^[A-Z][A-Z0-9 /,&()_-]{4,}$", line) and len(line.split()) <= 10:
        return True
    if _is_title_case_heading(line):
        return True
    return False


def _is_title_case_heading(line: str) -> bool:
    if len(line.split()) > 9:
        return False
    if line.endswith((".", ",", ";")):
        return False
    words = [word for word in re.split(r"\s+", line) if word]
    if len(words) < 2:
        return False
    significant = [word for word in words if re.search(r"[A-Za-z]", word)]
    if not significant:
        return False
    title_like = sum(1 for word in significant if word[0].isupper() or word.isupper())
    return title_like / len(significant) >= 0.7


def _normalize_heading(line: str) -> str:
    line = re.sub(r"^#{1,6}\s+", "", line)
    return re.sub(r"\s+", " ", line).strip()


def _update_section_stack(section_stack: list[str], heading: str) -> list[str]:
    numbered = re.match(r"^(\d+(?:\.\d+)*)\.?\s+(.+)$", heading)
    if not numbered:
        return [heading]

    level = numbered.group(1).count(".") + 1
    new_stack = section_stack[: max(0, level - 1)]
    new_stack.append(heading)
    return new_stack
