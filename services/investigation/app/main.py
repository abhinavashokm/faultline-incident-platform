from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from faultline_auth import configure_auth

from app.api.health import router as health_router
from app.core.config import Settings
from app.core.db import create_engine, create_session_factory
from app.core.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    if not settings.processing_internal_service_secret.strip():
        raise RuntimeError("PROCESSING_INTERNAL_SERVICE_SECRET must be configured")
    setup_logging(settings.log_level)
    configure_auth()

    engine = create_engine(settings)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    try:
        yield
    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Faultline Investigation Service",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(health_router)
    return app


app = create_app()
