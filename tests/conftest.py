from __future__ import annotations

import importlib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import httpx


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def api_client_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[Any, Any, Any]]:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")

    database_path = tmp_path / "app.sqlite"
    monkeypatch.setenv("API_DATABASE_PATH", str(database_path))

    import src.api.app as api_app_module

    api_app_module = importlib.reload(api_app_module)
    from src.api.dependencies import get_health_checker, get_repository
    from src.storage.repositories import AppRepository

    repository = AppRepository(database_path)
    app = api_app_module.create_app()

    async def repository_override() -> AppRepository:
        return repository

    async def health_override() -> dict[str, str]:
        return {
            "version": "1.0.0",
            "status": "ok",
            "qdrant": "ok",
            "database": "ok",
            "embedding_provider": "openai",
            "llm_provider": "openai_compatible",
            "collection": "enterprise_knowledge",
            "streaming": "enabled",
        }

    app.dependency_overrides[get_repository] = repository_override
    app.dependency_overrides[get_health_checker] = health_override

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        yield client, repository, app

    app.dependency_overrides.clear()
