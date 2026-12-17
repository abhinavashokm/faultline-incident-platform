"""Standalone entrypoint for running the Investigation async execution worker."""

from __future__ import annotations

import asyncio
import signal
from contextlib import suppress

from app.core.config import Settings
from app.core.db import create_engine, create_session_factory
from app.core.logging import setup_logging
from app.investigations.runtime import (
    build_investigation_service,
    build_investigation_worker,
)


async def run_worker() -> None:
    """Run the standalone investigation worker until SIGINT or SIGTERM."""
    settings = Settings()
    if not settings.processing_internal_service_secret.strip():
        raise RuntimeError("PROCESSING_INTERNAL_SERVICE_SECRET must be configured")
    setup_logging(settings.log_level)

    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    service = build_investigation_service(settings, session_factory)
    worker = build_investigation_worker(settings, service)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop_event.set)

    worker.start()
    try:
        await stop_event.wait()
    finally:
        await worker.stop()
        await engine.dispose()


def main() -> int:
    asyncio.run(run_worker())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
