import json

import pytest

from src.vectorstore.indexer import load_chunks


def test_chunks_loader_reads_valid_jsonl(tmp_path) -> None:
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text(
        json.dumps({"chunk_id": "chunk-1", "text": "Useful text"}) + "\n",
        encoding="utf-8",
    )

    chunks = load_chunks(chunks_path)

    assert chunks == [{"chunk_id": "chunk-1", "text": "Useful text"}]


def test_chunks_loader_rejects_empty_text(tmp_path) -> None:
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text(
        json.dumps({"chunk_id": "chunk-1", "text": "   "}) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="empty text"):
        load_chunks(chunks_path)
