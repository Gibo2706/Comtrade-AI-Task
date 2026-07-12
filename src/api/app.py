from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.dependencies import get_api_settings
from src.api.errors import register_exception_handlers
from src.api.routes.ask import router as ask_router
from src.api.routes.conversations import router as conversations_router
from src.api.routes.feedback import router as feedback_router
from src.api.routes.health import router as health_router
from src.api.routes.requests import router as requests_router
from src.api.routes.sources import router as sources_router
from src.api.routes.stats import router as stats_router
from src.config import load_environment
from src.storage.sqlite import initialize_database
from src.version import PROJECT_VERSION


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_api_settings()
    initialize_database(settings.database_path)
    yield


def create_app() -> FastAPI:
    load_environment()
    settings = get_api_settings()

    app = FastAPI(
        title="Comtrade Enterprise Knowledge Assistant API",
        version=PROJECT_VERSION,
        lifespan=_lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(conversations_router)
    app.include_router(ask_router)
    app.include_router(feedback_router)
    app.include_router(requests_router)
    app.include_router(sources_router)
    app.include_router(stats_router)
    return app


app = create_app()
