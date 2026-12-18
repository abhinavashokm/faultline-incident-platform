from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.llm_client import create_llm_client
from app.analysis.service import InvestigationAnalysisService
from app.clients.processing import ProcessingClient
from app.core.config import Settings
from app.evidence.collector import EvidenceCollector
from app.investigations.service import InvestigationService
from app.investigations.worker import InvestigationWorker
from app.knowledge.embedder import create_embedder
from app.knowledge.retriever import KnowledgeRetrieverService
from app.knowledge.service import KnowledgeIndexerService


def build_investigation_service(
    settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> InvestigationService:
    """Construct InvestigationService and its collaborators from Settings."""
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
    return InvestigationService(
        session_factory=session_factory,
        retriever=retriever,
        evidence_collector=evidence_collector,
        analysis_service=analysis_service,
    )


def build_investigation_worker(
    settings: Settings,
    service: InvestigationService,
) -> InvestigationWorker:
    """Construct InvestigationWorker from Settings."""
    return InvestigationWorker(
        service=service,
        poll_interval_seconds=settings.worker_poll_interval_seconds,
        max_concurrency=settings.worker_max_concurrency,
        batch_size=settings.worker_batch_size,
        stale_timeout_seconds=settings.worker_stale_timeout_seconds,
    )


def build_knowledge_indexer(
    settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> KnowledgeIndexerService:
    """Construct KnowledgeIndexerService from Settings."""
    embedder = create_embedder(settings)
    return KnowledgeIndexerService(
        session_factory=session_factory,
        embedder=embedder,
    )
