from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


MANIFEST_REQUIRED_FIELDS = {
    "doc_id",
    "title",
    "filename",
    "source_type",
    "source_url",
    "business_domain",
    "topic",
    "department",
    "confidentiality",
    "document_type",
    "language",
    "expected_use",
}

CHUNK_REQUIRED_FIELDS = {
    "chunk_id",
    "doc_id",
    "source",
    "title",
    "page_start",
    "page_end",
    "topic",
    "department",
    "confidentiality",
    "document_type",
    "source_type",
    "authority_rank",
    "content_hash",
    "text",
}


@dataclass(frozen=True)
class DocumentMetadata:
    doc_id: str
    title: str
    filename: str
    source_type: str
    source_url: str
    business_domain: str
    topic: str
    department: str
    confidentiality: str
    document_type: str
    language: str
    expected_use: str
    audience: str = "Enterprise IT and Security Teams"
    subtopic: str | None = None
    version: str = "unknown"
    effective_date: str = "unknown"

    @classmethod
    def from_manifest_entry(
        cls,
        entry: dict[str, Any],
        source_metadata: dict[str, str] | None = None,
    ) -> "DocumentMetadata":
        missing = MANIFEST_REQUIRED_FIELDS - set(entry)
        if missing:
            raise ValueError(
                f"Manifest entry {entry.get('doc_id', '<unknown>')} is missing fields: "
                f"{', '.join(sorted(missing))}"
            )

        source_metadata = source_metadata or {}
        return cls(
            doc_id=str(entry["doc_id"]),
            title=str(entry["title"]),
            filename=str(entry["filename"]),
            source_type=str(entry["source_type"]),
            source_url=str(entry["source_url"]),
            business_domain=str(entry["business_domain"]),
            topic=str(entry["topic"]),
            department=str(entry["department"]),
            confidentiality=str(entry["confidentiality"]),
            document_type=str(entry["document_type"]),
            language=str(entry["language"]),
            expected_use=str(entry["expected_use"]),
            audience=source_metadata.get("audience", "Enterprise IT and Security Teams"),
            version=source_metadata.get("version", "unknown"),
            effective_date=source_metadata.get("effective_date", "unknown"),
        )

    def pdf_path(self, raw_root: Path) -> Path:
        return raw_root / self.filename

    def normalized_language(self) -> str:
        value = self.language.strip().lower()
        if value in {"english", "en-us", "en_gb", "en-gb"}:
            return "en"
        return value or "unknown"

    def chunk_source_type(self) -> str:
        if self.source_type == "public":
            return "public_pdf"
        if self.source_type == "synthetic_internal":
            return "internal_pdf"
        return f"{self.source_type}_pdf"

    def authority_rank(self) -> int:
        if self.confidentiality.strip().lower() == "internal":
            return 1

        official_domains = (
            "nist.gov",
            "cisa.gov",
            "ec.europa.eu",
            "europa.eu",
        )
        source_url = self.source_url.lower()
        if any(domain in source_url for domain in official_domains):
            return 2

        title = self.title.lower()
        if title.startswith(("nist", "cisa", "european commission")):
            return 2

        return 3


@dataclass
class PageText:
    doc_id: str
    page_number: int
    raw_text: str
    cleaned_text: str = ""
    section: str = "Unknown section"
    section_path: list[str] = field(default_factory=lambda: ["Unknown section"])


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    source: str
    source_url: str
    title: str
    section: str
    section_path: list[str]
    page_start: int
    page_end: int
    business_domain: str
    topic: str
    subtopic: str | None
    department: str
    audience: str
    confidentiality: str
    document_type: str
    source_type: str
    authority_rank: int
    version: str
    effective_date: str
    language: str
    content_hash: str
    ingested_at: str
    text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ValidationResult:
    missing_required_metadata: list[str]
    warnings: list[str]
