from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Chunk


def write_chunks_jsonl(chunks: list[Chunk], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk.to_dict(), ensure_ascii=False, sort_keys=True))
            handle.write("\n")


def write_json_report(report: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def write_markdown_report(markdown: str, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(markdown, encoding="utf-8")


def write_sample_chunks(chunks: list[Chunk], output_path: Path) -> None:
    public_chunks = _select_distinct_document_chunks(
        [chunk for chunk in chunks if chunk.source_type == "public_pdf"],
        count=2,
    )
    internal_chunks = _select_distinct_document_chunks(
        [chunk for chunk in chunks if chunk.source_type == "internal_pdf"],
        count=2,
    )
    selected = public_chunks + internal_chunks

    lines = ["# Sample Chunks", ""]
    for index, chunk in enumerate(selected, start=1):
        preview = chunk.text[:1200].strip()
        if len(chunk.text) > len(preview):
            preview += "..."
        lines.extend(
            [
                f"## Sample {index}: {chunk.chunk_id}",
                "",
                f"- doc_id: `{chunk.doc_id}`",
                f"- title: {chunk.title}",
                f"- source: `{chunk.source}`",
                f"- page_range: {chunk.page_start}-{chunk.page_end}",
                f"- section: {chunk.section}",
                f"- topic: `{chunk.topic}`",
                f"- confidentiality: `{chunk.confidentiality}`",
                f"- authority_rank: `{chunk.authority_rank}`",
                f"- content_hash: `{chunk.content_hash}`",
                "",
                "```text",
                preview,
                "```",
                "",
            ]
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")


def _select_distinct_document_chunks(chunks: list[Chunk], count: int) -> list[Chunk]:
    selected: list[Chunk] = []
    seen_doc_ids: set[str] = set()

    for chunk in chunks:
        if chunk.doc_id in seen_doc_ids:
            continue
        selected.append(chunk)
        seen_doc_ids.add(chunk.doc_id)
        if len(selected) == count:
            return selected

    for chunk in chunks:
        if chunk in selected:
            continue
        selected.append(chunk)
        if len(selected) == count:
            break

    return selected
