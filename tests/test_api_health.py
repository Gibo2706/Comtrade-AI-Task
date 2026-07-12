import pytest


@pytest.mark.anyio
async def test_health_endpoint_returns_ok_with_mocked_dependencies(api_client_context) -> None:
    client, _, _ = api_client_context

    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "version": "1.0.0",
        "status": "ok",
        "qdrant": "ok",
        "database": "ok",
        "embedding_provider": "openai",
        "llm_provider": "openai_compatible",
        "collection": "enterprise_knowledge",
        "streaming": "enabled",
    }


@pytest.mark.anyio
async def test_fastapi_metadata_uses_release_version(api_client_context) -> None:
    _, _, app = api_client_context

    assert app.version == "1.0.0"
