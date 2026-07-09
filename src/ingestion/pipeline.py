from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .chunker import chunk_document
from .cleaner import clean_pages
from .manifest import load_manifest, validate_manifest_files
from .models import CHUNK_REQUIRED_FIELDS, Chunk, DocumentMetadata
from .pdf_loader import load_pdf_pages
from .report import build_ingestion_report, render_markdown_report
from .section_detector import annotate_sections
from .writer import (
    write_chunks_jsonl,
    write_json_report,
    write_markdown_report,
    write_sample_chunks,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_ROOT = PROJECT_ROOT / "data/raw"
PROCESSED_ROOT = PROJECT_ROOT / "data/processed"
MANIFEST_PATH = RAW_ROOT / "manifest.json"


def run_pipeline(
    manifest_path: Path = MANIFEST_PATH,
    raw_root: Path = RAW_ROOT,
    processed_root: Path = PROCESSED_ROOT,
) -> dict[str, object]:
    ingested_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    documents = load_manifest(manifest_path, raw_root)

    manifest_errors = validate_manifest_files(documents, raw_root)
    if manifest_errors:
        raise ValueError("Manifest validation failed:\n" + "\n".join(manifest_errors))

    all_chunks: list[Chunk] = []
    documents_processed: list[str] = []
    failed_documents: list[dict[str, str]] = []
    pages_per_document: dict[str, int] = {}
    empty_pages_per_document: dict[str, list[int]] = {}
    chunks_per_document: dict[str, int] = {document.doc_id: 0 for document in documents}
    warnings: list[str] = []

    for document in documents:
        try:
            document_chunks, empty_pages, page_count = _process_document(
                document,
                raw_root,
                ingested_at,
            )
            pages_per_document[document.doc_id] = page_count
            empty_pages_per_document[document.doc_id] = empty_pages
            chunks_per_document[document.doc_id] = len(document_chunks)

            if not document_chunks:
                raise ValueError("Document produced no chunks")

            all_chunks.extend(document_chunks)
            documents_processed.append(document.doc_id)
        except Exception as exc:
            failed_documents.append(
                {
                    "doc_id": document.doc_id,
                    "filename": document.filename,
                    "error": str(exc),
                }
            )
            warnings.append(f"{document.doc_id}: failed ingestion: {exc}")

    duplicate_ids = _duplicate_chunk_ids(all_chunks)
    if duplicate_ids:
        raise ValueError(f"Duplicate chunk_id values detected: {', '.join(sorted(duplicate_ids))}")

    chunks_missing_required_metadata = sum(
        1 for chunk in all_chunks if _missing_required_chunk_fields(chunk)
    )

    if chunks_missing_required_metadata:
        warnings.append(
            f"{chunks_missing_required_metadata} chunks are missing required metadata fields"
        )

    report = build_ingestion_report(
        total_documents_expected=len(documents),
        documents_processed=documents_processed,
        failed_documents=failed_documents,
        pages_per_document=pages_per_document,
        empty_pages_per_document=empty_pages_per_document,
        chunks=all_chunks,
        chunks_per_document=chunks_per_document,
        chunks_missing_required_metadata=chunks_missing_required_metadata,
        warnings=warnings,
    )

    write_chunks_jsonl(all_chunks, processed_root / "chunks.jsonl")
    write_json_report(report, processed_root / "ingestion_report.json")
    write_markdown_report(render_markdown_report(report), processed_root / "ingestion_report.md")
    write_sample_chunks(all_chunks, processed_root / "sample_chunks.md")

    _print_summary(report)
    return report


def _process_document(
    document: DocumentMetadata,
    raw_root: Path,
    ingested_at: str,
) -> tuple[list[Chunk], list[int], int]:
    pages = load_pdf_pages(document.pdf_path(raw_root), document.doc_id)
    empty_pages = [page.page_number for page in pages if not page.raw_text.strip()]
    clean_pages(pages)
    annotate_sections(document, pages)
    chunks = chunk_document(document, pages, ingested_at)
    _validate_chunks(chunks)
    return chunks, empty_pages, len(pages)


def _validate_chunks(chunks: list[Chunk]) -> None:
    for chunk in chunks:
        missing = _missing_required_chunk_fields(chunk)
        if missing:
            raise ValueError(f"{chunk.chunk_id} missing metadata fields: {', '.join(missing)}")
        if not chunk.text.strip():
            raise ValueError(f"{chunk.chunk_id} has empty text")
        if chunk.page_start < 1 or chunk.page_end < 1:
            raise ValueError(f"{chunk.chunk_id} has invalid page range")
        if chunk.page_start > chunk.page_end:
            raise ValueError(f"{chunk.chunk_id} has page_start greater than page_end")
        if not chunk.content_hash:
            raise ValueError(f"{chunk.chunk_id} is missing content_hash")


def _missing_required_chunk_fields(chunk: Chunk) -> list[str]:
    data = chunk.to_dict()
    return sorted(field for field in CHUNK_REQUIRED_FIELDS if data.get(field) in (None, ""))


def _duplicate_chunk_ids(chunks: list[Chunk]) -> set[str]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for chunk in chunks:
        if chunk.chunk_id in seen:
            duplicates.add(chunk.chunk_id)
        seen.add(chunk.chunk_id)
    return duplicates


def _print_summary(report: dict[str, object]) -> None:
    print("Ingestion complete")
    print(f"Documents expected: {report['total_documents_expected']}")
    print(f"Documents processed: {report['total_documents_processed']}")
    print(f"Documents failed: {report['total_documents_failed']}")
    print(f"Pages processed: {report['total_pages_processed']}")
    print(f"Chunks created: {report['total_chunks_created']}")
    print(f"Chunks missing section: {report['chunks_missing_section']}")
    print(f"Chunks missing required metadata: {report['chunks_missing_required_metadata']}")
    print(f"Outputs written to: {PROCESSED_ROOT}")


def main() -> None:
    run_pipeline()


if __name__ == "__main__":
    main()
