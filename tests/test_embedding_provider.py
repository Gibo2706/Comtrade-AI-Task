import pytest

from src.embeddings.openai_provider import OpenAIEmbeddingError, OpenAIEmbeddingProvider


def test_openai_provider_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with pytest.raises(OpenAIEmbeddingError, match="OPENAI_API_KEY"):
        OpenAIEmbeddingProvider()
