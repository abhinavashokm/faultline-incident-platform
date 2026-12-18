import asyncio
import logging
from contextlib import suppress
from typing import Protocol
from uuid import UUID

from app.core.constants import (
    DEFAULT_WORKER_BATCH_SIZE,
    DEFAULT_WORKER_MAX_CONCURRENCY,
    DEFAULT_WORKER_POLL_INTERVAL_SECONDS,
    DEFAULT_WORKER_STALE_TIMEOUT_SECONDS,
)
from app.core.exceptions import ConflictError, NotFoundError

logger = logging.getLogger(__name__)


class InvestigationRunnerServiceProtocol(Protocol):
    """Subset of InvestigationService used by the async execution worker."""

    async def list_pending_targets(
        self,
        *,
        limit: int,
    ) -> list[tuple[UUID, UUID, UUID]]: ...

    async def recover_stale_running(
        self,
        *,
        stale_after_seconds: float,
    ) -> int: ...

    async def run_investigation(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
    ) -> object: ...


class InvestigationWorker:
    """Async background worker that claims and executes pending investigations."""

    def __init__(
        self,
        *,
        service: InvestigationRunnerServiceProtocol,
        poll_interval_seconds: float = DEFAULT_WORKER_POLL_INTERVAL_SECONDS,
        max_concurrency: int = DEFAULT_WORKER_MAX_CONCURRENCY,
        batch_size: int = DEFAULT_WORKER_BATCH_SIZE,
        stale_timeout_seconds: float = DEFAULT_WORKER_STALE_TIMEOUT_SECONDS,
    ) -> None:
        if poll_interval_seconds <= 0:
            raise ValueError("poll_interval_seconds must be positive")
        if max_concurrency <= 0:
            raise ValueError("max_concurrency must be positive")
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        if stale_timeout_seconds <= 0:
            raise ValueError("stale_timeout_seconds must be positive")

        self._service = service
        self._poll_interval_seconds = poll_interval_seconds
        self._batch_size = batch_size
        self._stale_timeout_seconds = stale_timeout_seconds
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._wake_event = asyncio.Event()
        self._stop_event = asyncio.Event()
        self._in_flight: dict[UUID, asyncio.Task[None]] = {}
        self._loop_task: asyncio.Task[None] | None = None

    def notify(self) -> None:
        """Wake the worker loop immediately to check for newly queued work."""
        self._wake_event.set()

    @property
    def in_flight_count(self) -> int:
        return len(self._in_flight)

    def start(self) -> None:
        """Start the background worker loop if not already running."""
        if self._loop_task is not None and not self._loop_task.done():
            return
        self._stop_event.clear()
        self._loop_task = asyncio.create_task(self._run_loop(), name="investigation-worker")
        logger.info(
            "Investigation worker started (poll_interval=%.1fs, batch_size=%d)",
            self._poll_interval_seconds,
            self._batch_size,
        )

    async def stop(self) -> None:
        """Signal the worker loop to stop and wait for in-flight tasks to finish."""
        self._stop_event.set()
        self._wake_event.set()

        if self._loop_task is not None:
            with suppress(asyncio.CancelledError):
                await self._loop_task
            self._loop_task = None

        if self._in_flight:
            tasks = list(self._in_flight.values())
            await asyncio.gather(*tasks, return_exceptions=True)

        logger.info("Investigation worker stopped")

    async def _execute_one(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
    ) -> None:
        try:
            async with self._semaphore:
                try:
                    await self._service.run_investigation(
                        workspace_id=workspace_id,
                        project_id=project_id,
                        investigation_id=investigation_id,
                    )
                except (ConflictError, NotFoundError) as exc:
                    logger.info(
                        "Skipped investigation %s during worker execution: %s",
                        investigation_id,
                        exc,
                    )
                except Exception:
                    logger.exception(
                        "Unhandled error executing investigation %s in worker",
                        investigation_id,
                    )
        finally:
            self._in_flight.pop(investigation_id, None)

    async def run_once(self) -> list[asyncio.Task[None]]:
        """Recover stale running rows and dispatch available pending investigations."""
        recovered = await self._service.recover_stale_running(
            stale_after_seconds=self._stale_timeout_seconds,
        )
        if recovered > 0:
            logger.warning("Recovered %d stale running investigation(s)", recovered)

        targets = await self._service.list_pending_targets(limit=self._batch_size)
        spawned: list[asyncio.Task[None]] = []
        for workspace_id, project_id, investigation_id in targets:
            if investigation_id in self._in_flight:
                continue
            task = asyncio.create_task(
                self._execute_one(
                    workspace_id=workspace_id,
                    project_id=project_id,
                    investigation_id=investigation_id,
                ),
                name=f"investigation-{investigation_id}",
            )
            self._in_flight[investigation_id] = task
            spawned.append(task)
        return spawned

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            self._wake_event.clear()
            try:
                await self.run_once()
            except Exception:
                logger.exception("Error in investigation worker poll iteration")

            if self._stop_event.is_set():
                break

            with suppress(TimeoutError):
                await asyncio.wait_for(
                    self._wake_event.wait(),
                    timeout=self._poll_interval_seconds,
                )
