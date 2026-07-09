from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

from src.config import (
    CHUNKS_PATH,
    INDEX_ROOT,
    get_env_bool,
    get_env_str,
    load_environment,
    require_openai_embedding_provider,
)
from src.embeddings.openai_provider import OpenAIEmbeddingProvider
from src.vectorstore.qdrant_store import QdrantVectorStore


def load_chunks(chunks_path: Path = CHUNKS_PATH) -> list[dict[str, Any]]:
    if not chunks_path.exists():
        raise FileNotFoundError(f"Chunks file does not exist: {chunks_path}")

    chunks: list[dict[str, Any]] = []
    with chunks_path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number} in {chunks_path}") from exc

            _validate_chunk_record(chunk, line_number)
            chunks.append(chunk)

    if not chunks:
        raise ValueError(f"No chunks found in {chunks_path}")
    return chunks


def run_indexing(
    chunks_path: Path = CHUNKS_PATH,
    index_root: Path = INDEX_ROOT,
) -> dict[str, Any]:
    load_environment()

    started = perf_counter()
    started_at = _utc_now()
    chunks = load_chunks(chunks_path)
    require_openai_embedding_provider()
    provider = OpenAIEmbeddingProvider()
    batch_size = provider.batch_size
    collection_name = get_env_str("QDRANT_COLLECTION", "enterprise_knowledge")
    qdrant_url = get_env_str("QDRANT_URL", "http://localhost:6333")
    recreate_collection = get_env_bool("RECREATE_COLLECTION", True)
    approximate_total_characters = sum(len(chunk["text"]) for chunk in chunks)
    total_batches = math.ceil(len(chunks) / batch_size)

    _print_preflight_summary(
        chunks=chunks,
        approximate_total_characters=approximate_total_characters,
        provider=provider,
        batch_size=batch_size,
        collection_name=collection_name,
        qdrant_url=qdrant_url,
        recreate_collection=recreate_collection,
    )

    store = QdrantVectorStore(qdrant_url=qdrant_url, collection_name=collection_name)
    store.ensure_collection(vector_size=provider.dimension, recreate=recreate_collection)

    failed_chunks: list[dict[str, str]] = []
    total_chunks_indexed = 0

    for batch_index, batch in enumerate(_batched(chunks, batch_size), start=1):
        try:
            vectors = provider.embed_texts([chunk["text"] for chunk in batch])
            store.upsert_chunks(batch, vectors)
            total_chunks_indexed += len(batch)
            print(f"Indexed batch {batch_index}/{total_batches}: {len(batch)} chunks")
        except Exception as exc:
            error = str(exc)
            failed_chunks.extend(
                {"chunk_id": str(chunk.get("chunk_id", "<unknown>")), "error": error}
                for chunk in batch
            )
            print(f"Batch {batch_index}/{total_batches} failed: {error}")

    finished_at = _utc_now()
    duration_seconds = round(perf_counter() - started, 3)
    report = _build_indexing_report(
        collection_name=collection_name,
        qdrant_url=qdrant_url,
        provider=provider,
        total_chunks_loaded=len(chunks),
        total_chunks_indexed=total_chunks_indexed,
        total_batches=total_batches,
        failed_chunks=failed_chunks,
        batch_size=batch_size,
        approximate_total_characters=approximate_total_characters,
        started_at=started_at,
        finished_at=finished_at,
        duration_seconds=duration_seconds,
    )
    write_indexing_reports(report, index_root)
    _print_terminal_summary(report, index_root)

    if failed_chunks:
        raise RuntimeError(
            f"Indexing completed with {len(failed_chunks)} failed chunks. "
            f"See {index_root / 'indexing_report.md'}."
        )

    return report


def write_indexing_reports(report: dict[str, Any], index_root: Path = INDEX_ROOT) -> None:
    index_root.mkdir(parents=True, exist_ok=True)
    (index_root / "indexing_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (index_root / "indexing_report.md").write_text(
        render_markdown_report(report),
        encoding="utf-8",
    )


def render_markdown_report(report: dict[str, Any]) -> str:
    usage = report.get("openai_usage", {})
    failed_chunks = report.get("failed_chunks", [])
    lines = [
        "# Indexing Report",
        "",
        f"- collection_name: `{report['collection_name']}`",
        f"- qdrant_url: `{report['qdrant_url']}`",
        f"- embedding_provider: `{report['embedding_provider']}`",
        f"- embedding_model: `{report['embedding_model']}`",
        f"- embedding_dimensions: `{report['embedding_dimensions']}`",
        f"- vector_size: `{report['vector_size']}`",
        f"- distance_metric: `{report['distance_metric']}`",
        f"- total_chunks_loaded: `{report['total_chunks_loaded']}`",
        f"- total_chunks_indexed: `{report['total_chunks_indexed']}`",
        f"- total_batches: `{report['total_batches']}`",
        f"- failed_chunks: `{len(failed_chunks)}`",
        f"- batch_size: `{report['batch_size']}`",
        f"- approximate_total_characters: `{report['approximate_total_characters']}`",
        f"- openai_prompt_tokens: `{usage.get('prompt_tokens', 0)}`",
        f"- openai_total_tokens: `{usage.get('total_tokens', 0)}`",
        f"- started_at: `{report['started_at']}`",
        f"- finished_at: `{report['finished_at']}`",
        f"- duration_seconds: `{report['duration_seconds']}`",
        "",
    ]

    if failed_chunks:
        lines.extend(["## Failed Chunks", ""])
        for failed in failed_chunks[:50]:
            lines.append(f"- `{failed['chunk_id']}`: {failed['error']}")
        if len(failed_chunks) > 50:
            lines.append(f"- ... {len(failed_chunks) - 50} more")
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    try:
        run_indexing(chunks_path=args.chunks_path, index_root=args.index_root)
    except Exception as exc:
        print(f"Indexing failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Index processed chunks into Qdrant.")
    parser.add_argument(
        "--chunks-path",
        type=Path,
        default=CHUNKS_PATH,
        help="Path to processed chunks JSONL.",
    )
    parser.add_argument(
        "--index-root",
        type=Path,
        default=INDEX_ROOT,
        help="Directory where indexing reports are written.",
    )
    return parser


def _validate_chunk_record(chunk: Any, line_number: int) -> None:
    if not isinstance(chunk, dict):
        raise ValueError(f"Chunk line {line_number} must be a JSON object")
    if not str(chunk.get("chunk_id") or "").strip():
        raise ValueError(f"Chunk line {line_number} is missing chunk_id")
    if not isinstance(chunk.get("text"), str) or not chunk["text"].strip():
        raise ValueError(f"Chunk line {line_number} has empty text")


def _batched(items: Sequence[dict[str, Any]], batch_size: int) -> Iterable[list[dict[str, Any]]]:
    for start in range(0, len(items), batch_size):
        yield list(items[start : start + batch_size])


def _build_indexing_report(
    collection_name: str,
    qdrant_url: str,
    provider: OpenAIEmbeddingProvider,
    total_chunks_loaded: int,
    total_chunks_indexed: int,
    total_batches: int,
    failed_chunks: list[dict[str, str]],
    batch_size: int,
    approximate_total_characters: int,
    started_at: str,
    finished_at: str,
    duration_seconds: float,
) -> dict[str, Any]:
    return {
        "collection_name": collection_name,
        "qdrant_url": qdrant_url,
        "embedding_provider": provider.provider_name,
        "embedding_model": provider.model_name,
        "embedding_dimensions": provider.dimension,
        "vector_size": provider.dimension,
        "distance_metric": QdrantVectorStore.distance_metric,
        "total_chunks_loaded": total_chunks_loaded,
        "total_chunks_indexed": total_chunks_indexed,
        "total_batches": total_batches,
        "failed_chunks": failed_chunks,
        "batch_size": batch_size,
        "approximate_total_characters": approximate_total_characters,
        "openai_usage": provider.usage_totals,
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_seconds": duration_seconds,
    }


def _print_preflight_summary(
    chunks: list[dict[str, Any]],
    approximate_total_characters: int,
    provider: OpenAIEmbeddingProvider,
    batch_size: int,
    collection_name: str,
    qdrant_url: str,
    recreate_collection: bool,
) -> None:
    print("Indexing preflight summary")
    print(f"Chunks: {len(chunks)}")
    print(f"Approximate total characters: {approximate_total_characters}")
    print(f"Embedding provider: {provider.provider_name}")
    print(f"Embedding model: {provider.model_name}")
    print(f"Embedding dimensions: {provider.dimension}")
    print(f"Batch size: {batch_size}")
    print(f"Qdrant URL: {qdrant_url}")
    print(f"Collection: {collection_name}")
    print(f"Recreate collection: {recreate_collection}")


def _print_terminal_summary(report: dict[str, Any], index_root: Path) -> None:
    print("Indexing complete")
    print(f"Chunks loaded: {report['total_chunks_loaded']}")
    print(f"Chunks indexed: {report['total_chunks_indexed']}")
    print(f"Failed chunks: {len(report['failed_chunks'])}")
    print(f"Reports written to: {index_root}")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


if __name__ == "__main__":
    main()
