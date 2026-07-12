from __future__ import annotations

from statistics import mean
from typing import Any

from .models import Chunk


def build_ingestion_report(
    *,
    total_documents_expected: int,
    documents_processed: list[str],
    failed_documents: list[dict[str, str]],
    pages_per_document: dict[str, int],
    empty_pages_per_document: dict[str, list[int]],
    chunks: list[Chunk],
    chunks_per_document: dict[str, int],
    chunks_missing_required_metadata: int,
    warnings: list[str],
) -> dict[str, Any]:
    lengths = [len(chunk.text) for chunk in chunks]
    return {
        "total_documents_expected": total_documents_expected,
        "total_documents_processed": len(documents_processed),
        "total_documents_failed": len(failed_documents),
        "total_pages_processed": sum(pages_per_document.values()),
        "total_chunks_created": len(chunks),
        "chunks_per_document": chunks_per_document,
        "pages_per_document": pages_per_document,
        "empty_pages_per_document": empty_pages_per_document,
        "average_chunk_length_chars": round(mean(lengths), 2) if lengths else 0,
        "min_chunk_length_chars": min(lengths) if lengths else 0,
        "max_chunk_length_chars": max(lengths) if lengths else 0,
        "chunks_missing_section": sum(1 for chunk in chunks if chunk.section == "Unknown section"),
        "chunks_missing_required_metadata": chunks_missing_required_metadata,
        "failed_documents": failed_documents,
        "warnings": warnings,
    }


def render_markdown_report(report: dict[str, Any]) -> str:
    lines = [
        "# Ingestion Report",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Documents expected | {report['total_documents_expected']} |",
        f"| Documents processed | {report['total_documents_processed']} |",
        f"| Documents failed | {report['total_documents_failed']} |",
        f"| Pages processed | {report['total_pages_processed']} |",
        f"| Chunks created | {report['total_chunks_created']} |",
        f"| Average chunk length | {report['average_chunk_length_chars']} chars |",
        f"| Minimum chunk length | {report['min_chunk_length_chars']} chars |",
        f"| Maximum chunk length | {report['max_chunk_length_chars']} chars |",
        f"| Chunks missing section | {report['chunks_missing_section']} |",
        f"| Chunks missing required metadata | {report['chunks_missing_required_metadata']} |",
        "",
        "## Document Stats",
        "",
        "| Document | Pages | Empty pages | Chunks |",
        "|---|---:|---:|---:|",
    ]

    chunks_per_document = report["chunks_per_document"]
    empty_pages_per_document = report["empty_pages_per_document"]
    for doc_id, page_count in sorted(report["pages_per_document"].items()):
        empty_pages = empty_pages_per_document.get(doc_id, [])
        lines.append(
            f"| `{doc_id}` | {page_count} | {len(empty_pages)} | {chunks_per_document.get(doc_id, 0)} |"
        )

    lines.extend(["", "## Warnings", ""])
    warnings = report["warnings"]
    if warnings:
        for warning in warnings:
            lines.append(f"- {warning}")
    else:
        lines.append("- No warnings.")

    lines.extend(["", "## Failed Documents", ""])
    failed_documents = report["failed_documents"]
    if failed_documents:
        for item in failed_documents:
            lines.append(f"- `{item.get('doc_id')}`: {item.get('error')}")
    else:
        lines.append("- No failed documents.")

    lines.extend(
        [
            "",
            "## Quality Observations",
            "",
            f"- The pipeline created {report['total_chunks_created']} page-aware chunks from {report['total_documents_processed']} documents.",
            f"- {report['chunks_missing_section']} chunks use the fallback section label.",
            f"- {report['chunks_missing_required_metadata']} chunks are missing required metadata.",
            "- Pages with no extractable text are listed in the JSON report by document.",
            "",
            "## Release Check",
            "",
            (
                "Review `sample_chunks.md` after any ingestion change. Fail release "
                "verification if a document failed, required metadata is missing, "
                "or citation page ranges are invalid; then rebuild downstream "
                "indexes intentionally."
            ),
            "",
        ]
    )
    return "\n".join(lines)
