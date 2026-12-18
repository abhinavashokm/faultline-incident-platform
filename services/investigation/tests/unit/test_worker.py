import asyncio
from uuid import UUID, uuid4

from app.core.exceptions import ConflictError
from app.investigations.worker import (
    InvestigationRunnerServiceProtocol,
    InvestigationWorker,
)


class _FakeRunnerService(InvestigationRunnerServiceProtocol):
    def __init__(
        self,
        *,
        pending: list[tuple[UUID, UUID, UUID]] | None = None,
        recovered_count: int = 0,
        run_delay: float = 0.0,
        error: Exception | None = None,
    ) -> None:
        self.pending = list(pending or [])
        self.recovered_count = recovered_count
        self.run_delay = run_delay
        self.error = error
        self.recover_calls: list[float] = []
        self.ran: list[tuple[UUID, UUID, UUID]] = []
        self.active_now = 0
        self.max_active_seen = 0
        self.run_started = asyncio.Event()

    async def list_pending_targets(self, *, limit: int) -> list[tuple[UUID, UUID, UUID]]:
        return self.pending[:limit]

    async def recover_stale_running(self, *, stale_after_seconds: float) -> int:
        self.recover_calls.append(stale_after_seconds)
        return self.recovered_count

    async def run_investigation(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        investigation_id: UUID,
    ) -> object:
        self.active_now += 1
        self.max_active_seen = max(self.max_active_seen, self.active_now)
        self.run_started.set()
        try:
            if self.run_delay > 0:
                await asyncio.sleep(self.run_delay)
            if self.error is not None:
                raise self.error
            target = (workspace_id, project_id, investigation_id)
            self.ran.append(target)
            if target in self.pending:
                self.pending.remove(target)
            return target
        finally:
            self.active_now -= 1


async def test_worker_run_once_recovers_stale_and_executes_pending_with_bounded_concurrency() -> (
    None
):
    targets = [(uuid4(), uuid4(), uuid4()) for _ in range(4)]
    service = _FakeRunnerService(pending=targets, recovered_count=2, run_delay=0.02)
    worker = InvestigationWorker(
        service=service,
        max_concurrency=2,
        batch_size=10,
        stale_timeout_seconds=120.0,
    )

    tasks = await worker.run_once()
    assert len(tasks) == 4
    await asyncio.gather(*tasks)

    assert service.recover_calls == [120.0]
    assert service.max_active_seen == 2
    assert set(service.ran) == set(targets)
    assert worker.in_flight_count == 0


async def test_worker_skips_already_in_flight_investigations() -> None:
    target = (uuid4(), uuid4(), uuid4())
    service = _FakeRunnerService(pending=[target], run_delay=0.05)
    worker = InvestigationWorker(service=service)

    first_batch = await worker.run_once()
    second_batch = await worker.run_once()

    assert len(first_batch) == 1
    assert len(second_batch) == 0
    await asyncio.gather(*first_batch)
    assert service.ran == [target]


async def test_worker_handles_conflict_and_unexpected_errors_without_crashing() -> None:
    target = (uuid4(), uuid4(), uuid4())

    conflict_service = _FakeRunnerService(pending=[target], error=ConflictError("already running"))
    worker1 = InvestigationWorker(service=conflict_service)
    tasks1 = await worker1.run_once()
    await asyncio.gather(*tasks1)
    assert worker1.in_flight_count == 0

    crash_service = _FakeRunnerService(pending=[target], error=RuntimeError("boom"))
    worker2 = InvestigationWorker(service=crash_service)
    tasks2 = await worker2.run_once()
    await asyncio.gather(*tasks2)
    assert worker2.in_flight_count == 0


async def test_worker_start_notify_and_graceful_stop() -> None:
    target = (uuid4(), uuid4(), uuid4())
    service = _FakeRunnerService(pending=[], run_delay=0.01)
    worker = InvestigationWorker(service=service, poll_interval_seconds=60.0)

    worker.start()
    try:
        service.pending.append(target)
        worker.notify()
        await asyncio.wait_for(service.run_started.wait(), timeout=1.0)
    finally:
        await worker.stop()

    assert service.ran == [target]
    assert worker.in_flight_count == 0
