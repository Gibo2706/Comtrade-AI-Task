import json
import sqlite3

from src.embeddings.query_cache import QueryEmbeddingCache, cache_key


def test_query_embedding_cache_miss_then_store_then_hit(tmp_path) -> None:
    cache = QueryEmbeddingCache(tmp_path / "query_embeddings.sqlite")

    first = cache.get("What should I do?", "openai", "text-embedding-3-small", 3)
    assert first.embedding is None
    assert first.info.hit is False

    cache.store("What should I do?", "openai", "text-embedding-3-small", 3, [0.1, 0.2, 0.3])
    second = cache.get(" what SHOULD   I do? ", "openai", "text-embedding-3-small", 3)

    assert second.embedding == [0.1, 0.2, 0.3]
    assert second.info.hit is True


def test_query_embedding_cache_uses_model_in_key(tmp_path) -> None:
    cache = QueryEmbeddingCache(tmp_path / "query_embeddings.sqlite")

    cache.store("same query", "openai", "model-a", 2, [0.1, 0.2])

    assert cache.get("same query", "openai", "model-a", 2).info.hit is True
    assert cache.get("same query", "openai", "model-b", 2).info.hit is False


def test_query_embedding_cache_invalidates_dimension_mismatch(tmp_path) -> None:
    path = tmp_path / "query_embeddings.sqlite"
    cache = QueryEmbeddingCache(path)
    cache.store("same query", "openai", "model-a", 3, [0.1, 0.2, 0.3])
    key = cache_key("same query", "openai", "model-a", 3)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE query_embeddings SET embedding_json = ? WHERE query_hash = ?",
            (json.dumps([0.1, 0.2]), key),
        )

    lookup = cache.get("same query", "openai", "model-a", 3)

    assert lookup.embedding is None
    assert lookup.info.hit is False
    assert lookup.info.invalidated is True


def test_query_embedding_cache_disabled_bypasses_lookup(tmp_path) -> None:
    cache = QueryEmbeddingCache(tmp_path / "query_embeddings.sqlite", enabled=False)

    lookup = cache.get("same query", "openai", "model-a", 3)
    store_info = cache.store("same query", "openai", "model-a", 3, [0.1, 0.2, 0.3])

    assert lookup.embedding is None
    assert lookup.info.enabled is False
    assert store_info.enabled is False
    assert not (tmp_path / "query_embeddings.sqlite").exists()
