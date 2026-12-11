import asyncio
import logging
import signal
import sys
from pathlib import Path

# Ensure service root is in sys.path when executed directly as a script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import settings
from app.core.db import SessionLocal, engine
from app.errors.consumer import build_handler as build_errors_handler
from app.errors.publisher import AIOKafkaIssueEventPublisher
from app.errors.service import ErrorsService
from app.messaging.consumer import run_consumer
from app.perf.consumer import build_perf_handler
from app.perf.service import PerfService

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


async def run_errors_worker(stop_event: asyncio.Event | None = None) -> None:
    """Run errors consumer worker with graceful shutdown and database cleanup."""
    if stop_event is None:
        stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: stop_event.set())
        except (NotImplementedError, RuntimeError):
            pass

    publisher = AIOKafkaIssueEventPublisher(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        topic=settings.issue_events_topic,
    )
    service = ErrorsService(SessionLocal, publisher=publisher)
    handler = build_errors_handler(service)

    try:
        await publisher.start()
        await run_consumer(
            topic=settings.error_events_topic,
            group_id=settings.errors_consumer_group,
            handler=handler,
            bootstrap_servers=settings.kafka_bootstrap_servers,
            stop_event=stop_event,
            dlq_topic=settings.error_events_dlq_topic,
        )
    finally:
        logger.info("Stopping issue event publisher...")
        await publisher.stop()
        logger.info("Disposing database engine...")
        await engine.dispose()
        logger.info("Database engine disposed.")


async def run_perf_worker(stop_event: asyncio.Event | None = None) -> None:
    """Run performance consumer worker with graceful shutdown and database cleanup."""
    if stop_event is None:
        stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: stop_event.set())
        except (NotImplementedError, RuntimeError):
            pass

    service = PerfService(SessionLocal)
    handler = build_perf_handler(service)

    try:
        await run_consumer(
            topic=settings.performance_metrics_topic,
            group_id=settings.perf_consumer_group,
            handler=handler,
            bootstrap_servers=settings.kafka_bootstrap_servers,
            stop_event=stop_event,
            dlq_topic=settings.performance_metrics_dlq_topic,
        )
    finally:
        logger.info("Disposing database engine...")
        await engine.dispose()
        logger.info("Database engine disposed.")


def main() -> None:
    role = settings.worker_role.strip().lower()

    if role == "perf":
        setup_logging()
        logger.info("Starting Processing Service worker with ROLE=perf")
        asyncio.run(run_perf_worker())
    elif role == "errors":
        setup_logging()
        logger.info("Starting Processing Service worker with ROLE=errors")
        asyncio.run(run_errors_worker())
    else:
        setup_logging()
        logger.error("Unknown ROLE: %r. Valid roles are: 'errors', 'perf'", role)
        sys.exit(1)


if __name__ == "__main__":
    main()
