from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .models import DocumentMetadata, MANIFEST_REQUIRED_FIELDS


def load_manifest(
    manifest_path: Path = Path("data/raw/manifest.json"),
    raw_root: Path = Path("data/raw"),
) -> list[DocumentMetadata]:
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest file does not exist: {manifest_path}")

    with manifest_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    if not isinstance(payload, list):
        raise ValueError("Manifest must be a JSON array of document entries")

    documents: list[DocumentMetadata] = []
    seen_doc_ids: set[str] = set()

    for index, entry in enumerate(payload):
        if not isinstance(entry, dict):
            raise ValueError(f"Manifest entry at index {index} is not an object")

        missing = MANIFEST_REQUIRED_FIELDS - set(entry)
        if missing:
            raise ValueError(
                f"Manifest entry at index {index} is missing required fields: "
                f"{', '.join(sorted(missing))}"
            )

        doc_id = str(entry["doc_id"])
        if doc_id in seen_doc_ids:
            raise ValueError(f"Duplicate doc_id in manifest: {doc_id}")
        seen_doc_ids.add(doc_id)

        source_metadata = _load_source_metadata(entry, raw_root)
        documents.append(DocumentMetadata.from_manifest_entry(entry, source_metadata))

    return documents


def validate_manifest_files(
    documents: list[DocumentMetadata],
    raw_root: Path = Path("data/raw"),
) -> list[str]:
    errors: list[str] = []
    for document in documents:
        path = document.pdf_path(raw_root)
        if not path.exists():
            errors.append(f"{document.doc_id}: missing PDF file {path}")
            continue
        if path.suffix.lower() != ".pdf":
            errors.append(f"{document.doc_id}: manifest filename is not a PDF: {path}")
            continue
        if not _has_pdf_header(path):
            errors.append(f"{document.doc_id}: file does not start with %PDF-: {path}")
    return errors


def _has_pdf_header(path: Path) -> bool:
    with path.open("rb") as handle:
        return handle.read(5) == b"%PDF-"


def _load_source_metadata(entry: dict[str, Any], raw_root: Path) -> dict[str, str]:
    source_url = str(entry.get("source_url", ""))
    if not source_url.startswith("local://"):
        return {}

    local_path = Path(source_url.removeprefix("local://"))
    if not local_path.is_absolute():
        local_path = Path.cwd() / local_path
    if not local_path.exists():
        candidate = raw_root.parent.parent / local_path
        if candidate.exists():
            local_path = candidate

    if not local_path.exists():
        return {}

    metadata: dict[str, str] = {}
    table_rows = re.findall(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$", local_path.read_text(encoding="utf-8"), re.MULTILINE)
    for key, value in table_rows:
        normalized_key = key.strip().lower()
        normalized_value = value.strip()
        if normalized_key == "version":
            metadata["version"] = normalized_value
        elif normalized_key == "effective date":
            metadata["effective_date"] = normalized_value
        elif normalized_key == "audience":
            metadata["audience"] = normalized_value
    return metadata
