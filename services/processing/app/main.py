import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from faultline_auth import configure_auth

from app.core.config import settings
from app.errors.router import router as errors_router
from app.internal.router import router as internal_router
from app.perf.router import router as perf_router
from app.telemetry.router import router as telemetry_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Lifespan context manager for Processing service.

    Validates and configures authentication at boot so misconfiguration fails fast.
    """
    if not settings.internal_service_secret.strip():
        raise RuntimeError("INTERNAL_SERVICE_SECRET must be configured")
    logger.info("Configuring auth for Processing service...")
    configure_auth()
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application for the Processing HTTP API."""
    app = FastAPI(
        title="Faultline Processing Service",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Standardize validation error responses to {"detail": ...}
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": exc.errors()},
        )

    # Unauthenticated health check endpoint
    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    # Include errors module routers
    app.include_router(errors_router, prefix="/api/v1")

    # Include perf module routers
    app.include_router(perf_router, prefix="/api/v1")

    # Include telemetry status router
    app.include_router(telemetry_router, prefix="/api/v1")

    # Include internal service-to-service router
    app.include_router(internal_router, prefix="/api/v1")

    return app


app = create_app()
