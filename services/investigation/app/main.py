from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from faultline_auth import configure_auth

from app.analysis.llm_client import create_llm_client
from app.analysis.service import InvestigationAnalysisService
from app.api.health import router as health_router
from app.api.investigations import router as investigations_router
from app.clients.processing import ProcessingClient
from app.core.config import Settings
from app.core.db import create_engine, create_session_factory
from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import setup_logging
from app.evidence.collector import EvidenceCollector
from app.investigations.service import InvestigationService
from app.knowledge.embedder import create_embedder
from app.knowledge.retriever import KnowledgeRetrieverService


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    if not settings.processing_internal_service_secret.strip():
        raise RuntimeError("PROCESSING_INTERNAL_SERVICE_SECRET must be configured")
    setup_logging(settings.log_level)
    configure_auth()

    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    embedder = create_embedder(settings)
    retriever = KnowledgeRetrieverService(
        session_factory=session_factory,
        embedder=embedder,
        top_k_runbooks=settings.top_k_runbooks,
        top_k_incidents=settings.top_k_incidents,
        min_score=settings.min_score,
        query_max_chars=settings.query_max_chars,
    )
    processing_client = ProcessingClient(
        base_url=settings.processing_url,
        service_token=settings.processing_internal_service_secret,
        timeout_seconds=settings.evidence_http_timeout_seconds,
        retries=settings.evidence_http_retries,
    )
    evidence_collector = EvidenceCollector(
        processing_client=processing_client,
        max_issues=settings.evidence_max_issues,
    )
    llm_client = create_llm_client(settings)
    analysis_service = InvestigationAnalysisService(
        llm_client=llm_client,
        strong_match_threshold=settings.confidence_strong_threshold,
    )
    investigation_service = InvestigationService(
        session_factory=session_factory,
        retriever=retriever,
        evidence_collector=evidence_collector,
        analysis_service=analysis_service,
    )

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.investigation_service = investigation_service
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

    app.include_router(health_router)
    app.include_router(investigations_router)
    return app


app = create_app()
