import asyncio
import base64
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer, TopicPartition

from app.core.config import settings

logger = logging.getLogger(__name__)


class PermanentError(Exception):
    """Raised when an unrecoverable error occurs in a message handler.

    The consumer routes the message to a dead-letter queue (if configured)
    and commits the offset to avoid poison-pill loops.
    """


def _build_dlq_payload(
    msg: Any,
    group_id: str,
    error_type: str,
    exc: Exception,
    attempts: int,
) -> bytes:
    """Serialize a failed Kafka record and failure metadata for DLQ publishing."""
    raw_value = getattr(msg, "value", None)
    encoded_payload = base64.b64encode(raw_value).decode("ascii") if raw_value is not None else None
    envelope = {
        "original_topic": msg.topic,
        "original_partition": msg.partition,
        "original_offset": msg.offset,
        "consumer_group": group_id,
        "error_type": error_type,
        "error_message": str(exc),
        "attempts": attempts,
        "failed_at": datetime.now(UTC).isoformat(),
        "payload": encoded_payload,
    }
    return json.dumps(envelope).encode("utf-8")


async def _commit_offset(
    consumer: Any,
    tp: TopicPartition,
    next_offset: int,
    context: str,
) -> None:
    """Commit the next offset for a partition, logging on failure."""
    try:
        await consumer.commit({tp: next_offset})
    except Exception as commit_exc:
        logger.warning(
            "Offset commit failed%s for topic=%s partition=%d offset=%d: %s",
            f" ({context})" if context else "",
            tp.topic,
            tp.partition,
            next_offset,
            commit_exc,
        )


async def _publish_to_dlq(
    dlq_producer: Any,
    dlq_topic: str,
    msg: Any,
    group_id: str,
    error_type: str,
    exc: Exception,
    attempts: int,
) -> bool:
    """Publish a failed message to the DLQ topic. Returns True on success."""
    payload = _build_dlq_payload(msg, group_id, error_type, exc, attempts)
    try:
        await asyncio.wait_for(
            dlq_producer.send_and_wait(
                dlq_topic,
                value=payload,
                key=getattr(msg, "key", None),
            ),
            timeout=settings.kafka_producer_timeout_seconds,
        )
        logger.warning(
            "Published failed message to DLQ topic=%s from topic=%s partition=%d offset=%d (%s)",
            dlq_topic,
            msg.topic,
            msg.partition,
            msg.offset,
            error_type,
        )
        return True
    except Exception as dlq_exc:
        logger.error(
            "Failed to publish message to DLQ topic=%s from topic=%s partition=%d offset=%d: %s. "
            "Leaving offset uncommitted.",
            dlq_topic,
            msg.topic,
            msg.partition,
            msg.offset,
            dlq_exc,
        )
        return False


async def run_consumer(
    topic: str,
    group_id: str,
    handler: Callable[[bytes, str, int, int], Awaitable[None]],
    bootstrap_servers: str,
    stop_event: asyncio.Event | None = None,
    consumer: Any | None = None,
    dlq_topic: str | None = None,
    dlq_producer: Any | None = None,
) -> None:
    """Run single-message Kafka consumer with retry backoff, DLQ routing, and offset commit."""
    if stop_event is None:
        stop_event = asyncio.Event()

    created_internally = consumer is None
    if created_internally:
        consumer = AIOKafkaConsumer(
            topic,
            bootstrap_servers=bootstrap_servers,
            group_id=group_id,
            auto_offset_reset=settings.kafka_auto_offset_reset,
            enable_auto_commit=False,
        )

    if dlq_topic is not None and dlq_producer is None:
        dlq_producer = AIOKafkaProducer(bootstrap_servers=bootstrap_servers)

    logger.info(
        "Starting Kafka consumer: topic=%s group_id=%s bootstrap_servers=%s dlq_topic=%s",
        topic,
        group_id,
        bootstrap_servers,
        dlq_topic,
    )
    await consumer.start()
    logger.info("Kafka consumer started successfully")

    try:
        if dlq_producer is not None:
            await dlq_producer.start()

        while not stop_event.is_set():
            try:
                msg = await asyncio.wait_for(
                    consumer.getone(), timeout=settings.kafka_poll_timeout_seconds
                )
            except TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            except Exception as exc:
                if stop_event.is_set():
                    break
                logger.error("Error reading from Kafka: %s", exc)
                await asyncio.sleep(settings.kafka_read_error_sleep_seconds)
                continue

            tp = TopicPartition(msg.topic, msg.partition)
            attempt = 0

            while not stop_event.is_set():
                try:
                    await handler(msg.value, msg.topic, msg.partition, msg.offset)
                    # Commit offset only after successful processing
                    await _commit_offset(consumer, tp, msg.offset + 1, "")
                    break
                except PermanentError as exc:
                    logger.warning(
                        "Permanent error processing message on topic=%s partition=%d offset=%d: %s",
                        msg.topic,
                        msg.partition,
                        msg.offset,
                        exc,
                    )
                    if dlq_producer is not None and dlq_topic is not None:
                        published = await _publish_to_dlq(
                            dlq_producer,
                            dlq_topic,
                            msg,
                            group_id,
                            "permanent",
                            exc,
                            attempt + 1,
                        )
                        if not published:
                            stop_event.set()
                            break
                    # Commit offset only after DLQ publish succeeds (or when DLQ is not configured)
                    await _commit_offset(consumer, tp, msg.offset + 1, "after PermanentError")
                    break
                except Exception as exc:
                    attempt += 1
                    if attempt >= settings.max_retries:
                        if dlq_producer is not None and dlq_topic is not None:
                            logger.error(
                                "Exhausted %d retries for message on "
                                "topic=%s partition=%d offset=%d: %s. Routing to DLQ=%s.",
                                settings.max_retries,
                                msg.topic,
                                msg.partition,
                                msg.offset,
                                exc,
                                dlq_topic,
                            )
                            published = await _publish_to_dlq(
                                dlq_producer,
                                dlq_topic,
                                msg,
                                group_id,
                                "retries_exhausted",
                                exc,
                                attempt,
                            )
                            if published:
                                await _commit_offset(consumer, tp, msg.offset + 1, "after DLQ")
                            else:
                                stop_event.set()
                        else:
                            logger.error(
                                "Exhausted %d retries for message on "
                                "topic=%s partition=%d offset=%d: %s. Stopping consumer.",
                                settings.max_retries,
                                msg.topic,
                                msg.partition,
                                msg.offset,
                                exc,
                            )
                            stop_event.set()
                        break

                    backoff = min(
                        settings.backoff_base * (2 ** (attempt - 1)),
                        settings.backoff_cap,
                    )
                    logger.warning(
                        "Transient error on topic=%s partition=%d offset=%d "
                        "(attempt %d/%d): %s. Backing off %.2fs",
                        msg.topic,
                        msg.partition,
                        msg.offset,
                        attempt,
                        settings.max_retries,
                        exc,
                        backoff,
                    )
                    await asyncio.sleep(backoff)
                    consumer.seek(tp, msg.offset)
                    try:
                        msg = await consumer.getone()
                    except Exception as refetch_exc:
                        logger.error("Failed to re-fetch message after seek: %s", refetch_exc)
                        stop_event.set()
                        break

    finally:
        logger.info("Stopping Kafka consumer...")
        try:
            await consumer.stop()
        except Exception as exc:
            logger.warning("Error stopping Kafka consumer: %s", exc)
        if dlq_producer is not None:
            try:
                await dlq_producer.stop()
            except Exception as exc:
                logger.warning("Error stopping DLQ producer: %s", exc)
        logger.info("Kafka consumer stopped.")
