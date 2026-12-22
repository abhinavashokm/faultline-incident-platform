from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from faultline_auth import configure_auth

from app.api.health import router as health_router
from app.api.investigations import router as investigations_router
from app.api.runbooks import router as runbooks_router
from app.core.config import Settings
from app.core.db import create_engine, create_session_factory
from app.core.exceptions import (
    ConflictError,
    EmbeddingError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.logging import setup_logging
from app.investigations.runtime import (
    build_investigation_service,
    build_investigation_worker,
    build_knowledge_indexer,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    if not settings.processing_internal_service_secret.strip():
        raise RuntimeError("PROCESSING_INTERNAL_SERVICE_SECRET must be configured")
    setup_logging(settings.log_level)
    configure_auth()

    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    investigation_service = build_investigation_service(settings, session_factory)
    investigation_worker = build_investigation_worker(settings, investigation_service)
    knowledge_indexer = build_knowledge_indexer(settings, session_factory)

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.investigation_service = investigation_service
    app.state.investigation_worker = investigation_worker
    app.state.knowledge_indexer = knowledge_indexer

    if settings.worker_enabled:
        investigation_worker.start()
    try:
        yield
    finally:
        await investigation_worker.stop()
        await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Faultline Investigation Service",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.exception_handler(NotFoundError)
    async def _handle_not_found(_request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc) or "The requested resource was not found"},
        )

    @app.exception_handler(ConflictError)
    async def _handle_conflict(_request: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc) or "Conflict"},
        )

    @app.exception_handler(EmbeddingError)
    @app.exception_handler(ServiceUnavailableError)
    async def _handle_service_unavailable(
        _request: Request, exc: EmbeddingError | ServiceUnavailableError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": str(exc) or "Service unavailable"},
        )

    app.include_router(health_router)
    app.include_router(investigations_router)
    app.include_router(runbooks_router)
    return app


app = create_app()
