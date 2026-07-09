from __future__ import annotations

import hashlib
import re
from collections import defaultdict

from .models import Chunk, DocumentMetadata, PageText
from .section_detector import best_section_for_text


MIN_CHARS = 1800
MAX_CHARS = 3500
OVERLAP_CHARS = 400


def chunk_document(
    document: DocumentMetadata,
    pages: list[PageText],
    ingested_at: str,
    min_chars: int = MIN_CHARS,
    max_chars: int = MAX_CHARS,
    overlap_chars: int = OVERLAP_CHARS,
) -> list[Chunk]:
    blocks = _page_blocks(pages, max_chars=max_chars)
    if not blocks:
        return []

    chunks: list[Chunk] = []
    current: list[dict[str, object]] = []
    current_len = 0
    chunk_number_by_page: defaultdict[int, int] = defaultdict(int)

    for block in blocks:
        block_len = len(str(block["text"]))
        should_flush = current and current_len >= min_chars and current_len + block_len > max_chars
        if should_flush:
            chunks.append(_make_chunk(document, current, chunk_number_by_page, ingested_at))
            current = _tail_overlap(current, overlap_chars)
            current_len = sum(len(str(item["text"])) for item in current)

        current.append(block)
        current_len += block_len

    if current:
        if chunks and current_len < 500:
            previous = chunks.pop()
            merged_blocks = _chunk_to_blocks(previous) + current
            chunks.append(_make_chunk(document, merged_blocks, chunk_number_by_page, ingested_at))
        else:
            chunks.append(_make_chunk(document, current, chunk_number_by_page, ingested_at))

    return chunks


def normalized_hash_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(normalized_hash_text(text).encode("utf-8")).hexdigest()


def _page_blocks(pages: list[PageText], max_chars: int) -> list[dict[str, object]]:
    blocks: list[dict[str, object]] = []
    for page in pages:
        text = page.cleaned_text.strip()
        if not text:
            continue

        for paragraph in re.split(r"\n\s*\n", text):
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            for piece in _split_large_block(paragraph, max_chars):
                blocks.append(
                    {
                        "text": piece,
                        "page_start": page.page_number,
                        "page_end": page.page_number,
                        "section": page.section,
                        "section_path": page.section_path,
                    }
                )
    return blocks


def _split_large_block(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    sentences = re.split(r"(?<=[.!?])\s+", text)
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        if not current:
            current = sentence
            continue
        if len(current) + len(sentence) + 1 <= max_chars:
            current = f"{current} {sentence}"
        else:
            pieces.append(current.strip())
            current = sentence
    if current:
        pieces.append(current.strip())
    return pieces


def _tail_overlap(blocks: list[dict[str, object]], overlap_chars: int) -> list[dict[str, object]]:
    tail: list[dict[str, object]] = []
    total = 0
    for block in reversed(blocks):
        tail.insert(0, block)
        total += len(str(block["text"]))
        if total >= overlap_chars:
            break
    return tail


def _make_chunk(
    document: DocumentMetadata,
    blocks: list[dict[str, object]],
    chunk_number_by_page: defaultdict[int, int],
    ingested_at: str,
) -> Chunk:
    text = "\n\n".join(str(block["text"]).strip() for block in blocks if str(block["text"]).strip())
    page_start = min(int(block["page_start"]) for block in blocks)
    page_end = max(int(block["page_end"]) for block in blocks)

    chunk_number_by_page[page_start] += 1
    chunk_id = f"{document.doc_id}__p{page_start:03d}__chunk{chunk_number_by_page[page_start]:03d}"

    default_section = str(blocks[0].get("section") or "Unknown section")
    default_path = list(blocks[0].get("section_path") or ["Unknown section"])
    section, section_path = best_section_for_text(default_section, default_path, text)

    return Chunk(
        chunk_id=chunk_id,
        doc_id=document.doc_id,
        source=document.filename,
        source_url=document.source_url,
        title=document.title,
        section=section,
        section_path=section_path,
        page_start=page_start,
        page_end=page_end,
        business_domain=document.business_domain,
        topic=document.topic,
        subtopic=document.subtopic,
        department=document.department,
        audience=document.audience,
        confidentiality=document.confidentiality,
        document_type=document.document_type,
        source_type=document.chunk_source_type(),
        authority_rank=document.authority_rank(),
        version=document.version,
        effective_date=document.effective_date,
        language=document.normalized_language(),
        content_hash=content_hash(text),
        ingested_at=ingested_at,
        text=text,
    )


def _chunk_to_blocks(chunk: Chunk) -> list[dict[str, object]]:
    return [
        {
            "text": chunk.text,
            "page_start": chunk.page_start,
            "page_end": chunk.page_end,
            "section": chunk.section,
            "section_path": chunk.section_path,
        }
    ]
