from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

from src.config import CHUNKS_PATH, PROCESSED_ROOT
from src.ingestion.metadata_enrichment import (
    build_enrichment_report,
    enrich_chunks,
    read_jsonl,
    render_enrichment_report,
    validate_identity_preserved,
    write_jsonl,
)


DEFAULT_BACKUP_PATH = PROCESSED_ROOT / "chunks.backup_before_subtopic_enrichment.jsonl"
DEFAULT_REPORT_JSON_PATH = PROCESSED_ROOT / "enrichment_report.json"
DEFAULT_REPORT_MD_PATH = PROCESSED_ROOT / "enrichment_report.md"


def run_enrichment(
    chunks_path: Path = CHUNKS_PATH,
    backup_path: Path = DEFAULT_BACKUP_PATH,
    report_json_path: Path = DEFAULT_REPORT_JSON_PATH,
    report_md_path: Path = DEFAULT_REPORT_MD_PATH,
) -> dict[str, Any]:
    if not chunks_path.exists():
        raise FileNotFoundError(f"Chunks file does not exist: {chunks_path}")

    before_chunks = read_jsonl(chunks_path)
    if not before_chunks:
        raise ValueError(f"No chunks found in {chunks_path}")

    if not backup_path.exists():
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(chunks_path, backup_path)

    after_chunks = enrich_chunks(before_chunks)
    validate_identity_preserved(before_chunks, after_chunks)
    write_jsonl(after_chunks, chunks_path)

    report = build_enrichment_report(
        before_chunks=before_chunks,
        after_chunks=after_chunks,
        backup_path=backup_path,
    )
    report_json_path.parent.mkdir(parents=True, exist_ok=True)
    report_json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    report_md_path.parent.mkdir(parents=True, exist_ok=True)
    report_md_path.write_text(render_enrichment_report(report), encoding="utf-8")
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deterministically enrich processed chunk metadata.")
    parser.add_argument("--chunks-path", type=Path, default=CHUNKS_PATH)
    parser.add_argument("--backup-path", type=Path, default=DEFAULT_BACKUP_PATH)
    parser.add_argument("--report-json-path", type=Path, default=DEFAULT_REPORT_JSON_PATH)
    parser.add_argument("--report-md-path", type=Path, default=DEFAULT_REPORT_MD_PATH)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    try:
        report = run_enrichment(
            chunks_path=args.chunks_path,
            backup_path=args.backup_path,
            report_json_path=args.report_json_path,
            report_md_path=args.report_md_path,
        )
    except Exception as exc:
        print(f"Metadata enrichment failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    print("Metadata enrichment complete.")
    print(f"Chunks enriched: {report['changed_chunks_count']}")
    print(f"Subtopic null before: {report['subtopic_null_before']}")
    print(f"Subtopic null after: {report['subtopic_null_after']}")
    print(f"Reports written to: {args.report_json_path} and {args.report_md_path}")
    print("Metadata enrichment complete. Re-run `python -m src.vectorstore.indexer` to update Qdrant payloads.")


if __name__ == "__main__":
    main()
