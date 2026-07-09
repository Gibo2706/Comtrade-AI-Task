import pytest


@pytest.mark.anyio
async def test_health_endpoint_returns_ok_with_mocked_dependencies(api_client_context) -> None:
    client, _, _ = api_client_context

    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "qdrant": "ok",
        "database": "ok",
        "embedding_provider": "openai",
        "llm_provider": "openai_compatible",
        "collection": "enterprise_knowledge",
        "streaming": "enabled",
    }
