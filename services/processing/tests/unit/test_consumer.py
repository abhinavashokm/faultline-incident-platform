import asyncio
import base64
import json
import uuid
from datetime import UTC, datetime

import pytest
from aiokafka import TopicPartition

from app.core.config import settings
from app.messaging.consumer import PermanentError, run_consumer


class FakeRecord:
    def __init__(
        self,
        topic: str,
        partition: int,
        offset: int,
        value: bytes,
        key: bytes = b"",
    ) -> None:
        self.topic = topic
        self.partition = partition
        self.offset = offset
        self.value = value
        self.key = key


class FakeAIOKafkaConsumer:
    def __init__(self, records: list[FakeRecord]) -> None:
        self.records = records
        self.position = 0
        self.committed_offsets: dict[TopicPartition, int] = {}
        self.seek_history: list[tuple[TopicPartition, int]] = []
        self.started = False
        self.stopped = False

    async def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.stopped = True

    async def getone(self) -> FakeRecord:
        if self.position < len(self.records):
            rec = self.records[self.position]
            self.position += 1
            return rec
        # When all records have been read, yield to loop
        await asyncio.sleep(0.05)
        raise TimeoutError()

    def seek(self, partition: TopicPartition, offset: int) -> None:
        self.seek_history.append((partition, offset))
        for i, rec in enumerate(self.records):
            if (
                rec.topic == partition.topic
                and rec.partition == partition.partition
                and rec.offset == offset
            ):
                self.position = i
                return
        self.position = offset

    async def commit(self, offsets: dict[TopicPartition, int] | None = None) -> None:
        if offsets:
            self.committed_offsets.update(offsets)


def make_valid_message(event_id: str | None = None) -> bytes:
    eid = event_id or str(uuid.uuid4())
    payload = {
        "schema_version": 1,
        "event_id": eid,
        "workspace_id": str(uuid.uuid4()),
        "project_id": str(uuid.uuid4()),
        "received_at": datetime.now(UTC).isoformat(),
        "payload": {
            "event_id": eid,
            "occurred_at": datetime.now(UTC).isoformat(),
            "exception_type": "RuntimeError",
            "message": "failure",
            "stack_frames": [],
            "event_type": "error",
            "level": "error",
        },
    }
    return json.dumps(payload).encode("utf-8")


@pytest.mark.asyncio
async def test_offset_committed_only_after_service_call_succeeds(monkeypatch):
    monkeypatch.setattr(settings, "backoff_base", 0.01)
    monkeypatch.setattr(settings, "backoff_cap", 0.05)

    rec = FakeRecord(topic="error-events", partition=0, offset=10, value=make_valid_message())
    consumer = FakeAIOKafkaConsumer([rec])
    stop_event = asyncio.Event()

    processed: list[int] = []

    async def handler(raw: bytes, topic: str, partition: int, offset: int) -> None:
        processed.append(offset)
        # Stop loop after processing
        stop_event.set()

    await run_consumer(
        topic="error-events",
        group_id="test-group",
        handler=handler,
        bootstrap_servers="localhost:9092",
        stop_event=stop_event,
        consumer=consumer,
    )

    tp = TopicPartition("error-events", 0)
    assert processed == [10]
    assert consumer.committed_offsets.get(tp) == 11
    assert consumer.stopped is True


@pytest.mark.asyncio
async def test_poison_message_offset_committed_and_next_message_processed(monkeypatch):
    monkeypatch.setattr(settings, "backoff_base", 0.01)
    monkeypatch.setattr(settings, "backoff_cap", 0.05)

    # Message 0: invalid flat poison message
    poison_raw = b'{"legacy": true}'
    rec0 = FakeRecord(topic="error-events", partition=0, offset=0, value=poison_raw)
    # Message 1: valid message
    rec1 = FakeRecord(topic="error-events", partition=0, offset=1, value=make_valid_message())

    consumer = FakeAIOKafkaConsumer([rec0, rec1])
    stop_event = asyncio.Event()
    processed_offsets: list[int] = []

    async def handler(raw: bytes, topic: str, partition: int, offset: int) -> None:
        if offset == 0:
            raise PermanentError("Poison pill invalid schema")
        processed_offsets.append(offset)
        stop_event.set()

    await run_consumer(
        topic="error-events",
        group_id="test-group",
        handler=handler,
        bootstrap_servers="localhost:9092",
        stop_event=stop_event,
        consumer=consumer,
    )

    tp = TopicPartition("error-events", 0)
    # Offset 1 (poison skipped) and offset 2 (valid processed) both committed
    assert consumer.committed_offsets.get(tp) == 2
    assert processed_offsets == [1]


@pytest.mark.asyncio
async def test_transient_error_offset_not_committed_and_reprocessed(monkeypatch):
    monkeypatch.setattr(settings, "backoff_base", 0.01)
    monkeypatch.setattr(settings, "backoff_cap", 0.05)

    rec = FakeRecord(topic="error-events", partition=0, offset=5, value=make_valid_message())
    consumer = FakeAIOKafkaConsumer([rec])
    stop_event = asyncio.Event()

    attempts = 0

    async def handler(raw: bytes, topic: str, partition: int, offset: int) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            # Simulate transient DB connection failure
            raise ConnectionError("DB connection dropped")
        # Second attempt succeeds
        stop_event.set()

    await run_consumer(
        topic="error-events",
        group_id="test-group",
        handler=handler,
        bootstrap_servers="localhost:9092",
        stop_event=stop_event,
        consumer=consumer,
    )

    tp = TopicPartition("error-events", 0)
    assert attempts == 2
    assert (tp, 5) in consumer.seek_history
    assert consumer.committed_offsets.get(tp) == 6


@pytest.mark.asyncio
async def test_shutdown_signal_stops_cleanly():
    stop_event = asyncio.Event()
    consumer = FakeAIOKafkaConsumer([])

    # Immediately set stop event
    stop_event.set()

    async def handler(raw: bytes, topic: str, partition: int, offset: int) -> None:
        pass

    await run_consumer(
        topic="error-events",
        group_id="test-group",
        handler=handler,
        bootstrap_servers="localhost:9092",
        stop_event=stop_event,
        consumer=consumer,
    )

    assert consumer.started is True
    assert consumer.stopped is True


class FakeDLQProducer:
    def __init__(self, fail_send: bool = False) -> None:
        self.fail_send = fail_send
        self.started = False
        self.stopped = False
        self.sent: list[tuple[str, bytes, bytes | None]] = []

    async def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.stopped = True

    async def send_and_wait(self, topic: str, value: bytes, key: bytes | None = None) -> None:
        if self.fail_send:
            raise RuntimeError("DLQ broker unavailable")
        self.sent.append((topic, value, key))


@pytest.mark.asyncio
async def test_permanent_error_publishes_to_dlq_and_commits_offset(monkeypatch):
    monkeypatch.setattr(settings, "backoff_base", 0.001)
    monkeypatch.setattr(settings, "backoff_cap", 0.005)

    poison_raw = b'{"legacy": true}'
    rec0 = FakeRecord(topic="error-events", partition=0, offset=0, value=poison_raw, key=b"proj-1")
    rec1 = FakeRecord(topic="error-events", partition=0, offset=1, value=make_valid_message())

    consumer = FakeAIOKafkaConsumer([rec0, rec1])
    dlq_producer = FakeDLQProducer()
    stop_event = asyncio.Event()
    processed_offsets: list[int] = []

    async def handler(raw: bytes, topic: str, partition: int, offset: int) -> None:
        if offset == 0:
            raise PermanentError("Poison pill invalid schema")
        processed_offsets.append(offset)
        stop_event.set()

    await run_consumer(
        topic="error-events",
        group_id="test-group",
        handler=handler,
        bootstrap_servers="localhost:9092",
        stop_event=stop_event,
        consumer=consumer,
        dlq_topic="error-events-dlq",
        dlq_producer=dlq_producer,
    )

    tp = TopicPartition("error-events", 0)
    assert dlq_producer.started is True
    assert dlq_producer.stopped is True
    assert len(dlq_producer.sent) == 1
    dlq_topic, dlq_value, dlq_key = dlq_producer.sent[0]
    assert dlq_topic == "error-events-dlq"
    assert dlq_key == b"proj-1"
    envelope = json.loads(dlq_value.decode("utf-8"))
    assert envelope["original_topic"] == "error-events"
    assert envelope["original_partition"] == 0
    assert envelope["original_offset"] == 0
    assert envelope["consumer_group"] == "test-group"
    assert envelope["error_type"] == "permanent"
    assert "Poison pill invalid schema" in envelope["error_message"]
    assert base64.b64decode(envelope["payload"]) == poison_raw
    assert processed_offsets == [1]
    assert consumer.committed_offsets.get(tp) == 2


@pytest.mark.asyncio
async def test_exhausted_retries_publishes_to_dlq_and_continues(monkeypatch):
    monkeypatch.setattr(settings, "max_retries", 2)
    monkeypatch.setattr(settings, "backoff_base", 0.001)
    monkeypatch.setattr(settings, "backoff_cap", 0.005)

    rec0 = FakeRecord(topic="error-events", partition=0, offset=0, value=make_valid_message())
    rec1 = FakeRecord(topic="error-events", partition=0, offset=1, value=make_valid_message())

    consumer = FakeAIOKafkaConsumer([rec0, rec1])
    dlq_producer = FakeDLQProducer()
    stop_event = asyncio.Event()
    processed_offsets: list[int] = []

    async def handler(raw: bytes, topic: str, partition: int, offset: int) -> None:
        if offset == 0:
            raise ConnectionError("DB unavailable")
        processed_offsets.append(offset)
        stop_event.set()

    await run_consumer(
        topic="error-events",
        group_id="test-group",
        handler=handler,
        bootstrap_servers="localhost:9092",
        stop_event=stop_event,
        consumer=consumer,
        dlq_topic="error-events-dlq",
        dlq_producer=dlq_producer,
    )

    tp = TopicPartition("error-events", 0)
    assert len(dlq_producer.sent) == 1
    _, dlq_value, _ = dlq_producer.sent[0]
    envelope = json.loads(dlq_value.decode("utf-8"))
    assert envelope["error_type"] == "retries_exhausted"
    assert envelope["attempts"] == 2
    assert envelope["original_offset"] == 0
    assert processed_offsets == [1]
    assert consumer.committed_offsets.get(tp) == 2


@pytest.mark.asyncio
async def test_dlq_publish_failure_leaves_offset_uncommitted(monkeypatch):
    monkeypatch.setattr(settings, "backoff_base", 0.001)
    monkeypatch.setattr(settings, "backoff_cap", 0.005)

    rec0 = FakeRecord(topic="error-events", partition=0, offset=0, value=b"bad")
    consumer = FakeAIOKafkaConsumer([rec0])
    dlq_producer = FakeDLQProducer(fail_send=True)
    stop_event = asyncio.Event()

    async def handler(raw: bytes, topic: str, partition: int, offset: int) -> None:
        raise PermanentError("bad payload")

    await run_consumer(
        topic="error-events",
        group_id="test-group",
        handler=handler,
        bootstrap_servers="localhost:9092",
        stop_event=stop_event,
        consumer=consumer,
        dlq_topic="error-events-dlq",
        dlq_producer=dlq_producer,
    )

    tp = TopicPartition("error-events", 0)
    assert tp not in consumer.committed_offsets
    assert stop_event.is_set() is True
    assert dlq_producer.stopped is True
