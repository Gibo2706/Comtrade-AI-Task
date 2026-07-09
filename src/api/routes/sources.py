from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from src.api.schemas import SourceMetadataResponse
from src.config import PROJECT_ROOT


router = APIRouter(prefix="/sources", tags=["sources"])

RAW_ROOT = PROJECT_ROOT / "data" / "raw"
MANIFEST_PATH = RAW_ROOT / "manifest.json"
DOC_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


@router.get("/{doc_id}/pdf", name="source_pdf")
async def source_pdf(doc_id: str, page: int | None = None) -> FileResponse:
    del page
    return _source_pdf_response(doc_id)


@router.head("/{doc_id}/pdf", include_in_schema=False, name="source_pdf_head")
async def source_pdf_head(doc_id: str, page: int | None = None) -> FileResponse:
    del page
    return _source_pdf_response(doc_id)


def _source_pdf_response(doc_id: str) -> FileResponse:
    manifest_entry = _get_manifest_entry(doc_id)
    pdf_path = _pdf_path_from_manifest(manifest_entry)
    if pdf_path is None or not pdf_path.is_file():
        raise HTTPException(status_code=404, detail="source PDF was not found")

    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=pdf_path.name,
        content_disposition_type="inline",
    )


@router.get(
    "/{doc_id}/metadata",
    response_model=SourceMetadataResponse,
    name="source_metadata",
)
async def source_metadata(doc_id: str, request: Request) -> SourceMetadataResponse:
    manifest_entry = _get_manifest_entry(doc_id)
    pdf_path = _pdf_path_from_manifest(manifest_entry)
    if pdf_path is None or not pdf_path.is_file():
        raise HTTPException(status_code=404, detail="source PDF was not found")

    return SourceMetadataResponse(
        doc_id=str(manifest_entry["doc_id"]),
        title=str(manifest_entry.get("title") or ""),
        filename=str(manifest_entry.get("filename") or ""),
        source_type=str(manifest_entry.get("source_type") or ""),
        topic=str(manifest_entry.get("topic") or ""),
        confidentiality=str(manifest_entry.get("confidentiality") or ""),
        pdf_url=str(request.url_for("source_pdf", doc_id=doc_id)),
    )


def _get_manifest_entry(doc_id: str) -> dict[str, Any]:
    if not DOC_ID_PATTERN.fullmatch(doc_id):
        raise HTTPException(status_code=400, detail="invalid doc_id")

    entry = _manifest_by_doc_id().get(doc_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="doc_id was not found")
    return entry


@lru_cache(maxsize=1)
def _manifest_by_doc_id() -> dict[str, dict[str, Any]]:
    try:
        raw_entries = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(f"Missing manifest file: {MANIFEST_PATH}") from exc

    if not isinstance(raw_entries, list):
        raise RuntimeError("Manifest must contain a list of documents")

    entries: dict[str, dict[str, Any]] = {}
    for raw_entry in raw_entries:
        if not isinstance(raw_entry, dict):
            continue
        doc_id = raw_entry.get("doc_id")
        if isinstance(doc_id, str) and DOC_ID_PATTERN.fullmatch(doc_id):
            entries[doc_id] = raw_entry
    return entries


def _pdf_path_from_manifest(entry: dict[str, Any]) -> Path | None:
    filename = entry.get("filename")
    if not isinstance(filename, str) or not filename.endswith(".pdf"):
        return None
    candidate = (RAW_ROOT / filename).resolve()
    raw_root = RAW_ROOT.resolve()
    try:
        candidate.relative_to(raw_root)
    except ValueError:
        return None
    return candidate
