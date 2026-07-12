from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from typing import Any


PAYLOAD_FIELDS = (
    "chunk_id",
    "doc_id",
    "source",
    "source_url",
    "title",
    "section",
    "section_path",
    "page_start",
    "page_end",
    "business_domain",
    "topic",
    "subtopic",
    "chunk_type",
    "retrieval_priority",
    "department",
    "audience",
    "confidentiality",
    "document_type",
    "source_type",
    "authority_rank",
    "version",
    "effective_date",
    "language",
    "content_hash",
    "ingested_at",
    "text",
)

REQUIRED_PAYLOAD_FIELDS = (
    "chunk_id",
    "doc_id",
    "source",
    "title",
    "page_start",
    "page_end",
    "text",
)


def deterministic_point_id(chunk_id: str) -> str:
    if not isinstance(chunk_id, str) or not chunk_id.strip():
        raise ValueError("chunk_id is required to create a Qdrant point ID")

    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"comtrade-ai-task/chunks/{chunk_id}"))


def build_payload(chunk: Mapping[str, Any]) -> dict[str, Any]:
    missing = [field for field in REQUIRED_PAYLOAD_FIELDS if chunk.get(field) in (None, "")]
    if missing:
        raise ValueError(f"Chunk is missing required payload fields: {', '.join(missing)}")

    return {field: chunk.get(field) for field in PAYLOAD_FIELDS}


class QdrantVectorStore:
    distance_metric = "Cosine"

    def __init__(
        self,
        qdrant_url: str,
        collection_name: str,
        timeout_seconds: float = 1.5,
    ) -> None:
        if not qdrant_url:
            raise ValueError("qdrant_url is required")
        if not collection_name:
            raise ValueError("collection_name is required")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")

        try:
            from qdrant_client import QdrantClient
        except ImportError as exc:
            raise RuntimeError(
                "The qdrant-client package is required. Install dependencies with "
                "`python -m pip install -r requirements.txt`."
            ) from exc

        self.qdrant_url = qdrant_url
        self.collection_name = collection_name
        self.client = QdrantClient(url=qdrant_url, timeout=timeout_seconds)

    def ensure_collection(self, vector_size: int, recreate: bool) -> None:
        if vector_size <= 0:
            raise ValueError("vector_size must be positive")

        if recreate and self._collection_exists():
            self.client.delete_collection(collection_name=self.collection_name)

        if not self._collection_exists():
            self._create_collection(vector_size)

    def upsert_chunks(
        self,
        chunks: Sequence[Mapping[str, Any]],
        vectors: Sequence[Sequence[float]],
    ) -> None:
        if len(chunks) != len(vectors):
            raise ValueError(
                f"Cannot upsert {len(chunks)} chunks with {len(vectors)} vectors"
            )
        if not chunks:
            return

        from qdrant_client import models

        points = [
            models.PointStruct(
                id=deterministic_point_id(str(chunk["chunk_id"])),
                vector=list(vector),
                payload=build_payload(chunk),
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        self.client.upsert(
            collection_name=self.collection_name,
            points=points,
            wait=True,
        )

    def search(
        self,
        query_vector: Sequence[float],
        top_k: int,
        query_filter: Any | None = None,
    ) -> list[Any]:
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        if not query_vector:
            raise ValueError("query_vector is required")

        response = self.client.query_points(
            collection_name=self.collection_name,
            query=list(query_vector),
            query_filter=query_filter,
            limit=top_k,
            with_payload=True,
        )
        return list(getattr(response, "points", response))

    def _collection_exists(self) -> bool:
        return bool(self.client.collection_exists(collection_name=self.collection_name))

    def _create_collection(self, vector_size: int) -> None:
        from qdrant_client import models

        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config=models.VectorParams(
                size=vector_size,
                distance=models.Distance.COSINE,
            ),
        )
