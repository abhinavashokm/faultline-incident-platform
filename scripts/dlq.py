#!/usr/bin/env python3
"""Inspect and replay messages from Faultline Kafka Dead-Letter Queue (DLQ) topics.

Examples:
    # Inspect up to 20 messages in error-events-dlq (does not commit offsets)
    python scripts/dlq.py inspect --dlq-topic error-events-dlq --show-payload

    # Dry-run replay of retries_exhausted messages
    python scripts/dlq.py replay --dlq-topic error-events-dlq --dry-run

    # Replay all messages (including permanent errors) back to their original topic
    python scripts/dlq.py replay --dlq-topic error-events-dlq --error-type all
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import sys
from typing import Any

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer, TopicPartition


def _decode_dlq_envelope(raw: bytes | None) -> dict[str, Any] | None:
    if raw is None:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _decode_payload(encoded: str | None) -> bytes | None:
    if encoded is None:
        return None
    try:
        return base64.b64decode(encoded, validate=True)
    except Exception:
        return None


def _format_payload_preview(raw_payload: bytes | None) -> str:
    if raw_payload is None:
        return "<empty>"
    try:
        text = raw_payload.decode("utf-8")
        parsed = json.loads(text)
        return json.dumps(parsed, indent=2)
    except Exception:
        return repr(raw_payload)


async def inspect_dlq(
    bootstrap_servers: str,
    dlq_topic: str,
    limit: int,
    show_payload: bool,
    poll_timeout_ms: int,
) -> int:
    """Read and print DLQ messages without committing offsets."""
    consumer = AIOKafkaConsumer(
        dlq_topic,
        bootstrap_servers=bootstrap_servers,
        group_id=None,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    await consumer.start()
    count = 0
    try:
        while count < limit:
            batch = await consumer.getmany(timeout_ms=poll_timeout_ms, max_records=limit - count)
            if not batch:
                break
            for records in batch.values():
                for msg in records:
                    count += 1
                    envelope = _decode_dlq_envelope(msg.value)
                    if envelope is None:
                        print(
                            f"[dlq_offset={msg.offset} partition={msg.partition}] "
                            f"<non-JSON DLQ record: {len(msg.value or b'')} bytes>"
                        )
                        continue

                    print(
                        f"[dlq_offset={msg.offset} partition={msg.partition}] "
                        f"error_type={envelope.get('error_type')} "
                        f"original={envelope.get('original_topic')}[{envelope.get('original_partition')}]"
                        f"@{envelope.get('original_offset')} "
                        f"attempts={envelope.get('attempts')} "
                        f"failed_at={envelope.get('failed_at')}\n"
                        f"  error: {envelope.get('error_message')}"
                    )
                    if show_payload:
                        raw_payload = _decode_payload(envelope.get("payload"))
                        print(f"  payload:\n{_format_payload_preview(raw_payload)}")
                    if count >= limit:
                        break
        print(f"\nInspected {count} message(s) from '{dlq_topic}'.")
        return 0
    finally:
        await consumer.stop()


async def replay_dlq(
    bootstrap_servers: str,
    dlq_topic: str,
    group_id: str,
    error_type_filter: str,
    target_topic_override: str | None,
    limit: int | None,
    dry_run: bool,
    poll_timeout_ms: int,
) -> int:
    """Replay matching DLQ messages back to their original (or override) topic."""
    consumer = AIOKafkaConsumer(
        dlq_topic,
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    producer = None if dry_run else AIOKafkaProducer(bootstrap_servers=bootstrap_servers)

    await consumer.start()
    if producer is not None:
        await producer.start()

    seen = 0
    replayed = 0
    skipped = 0
    try:
        while limit is None or seen < limit:
            max_records = 100 if limit is None else min(100, limit - seen)
            batch = await consumer.getmany(timeout_ms=poll_timeout_ms, max_records=max_records)
            if not batch:
                break

            for tp, records in batch.items():
                for msg in records:
                    seen += 1
                    envelope = _decode_dlq_envelope(msg.value)
                    if envelope is None:
                        print(
                            f"SKIP dlq_offset={msg.offset}: invalid DLQ JSON envelope",
                            file=sys.stderr,
                        )
                        skipped += 1
                        continue

                    err_type = str(envelope.get("error_type", ""))
                    if error_type_filter != "all" and err_type != error_type_filter:
                        skipped += 1
                        if not dry_run:
                            await consumer.commit({tp: msg.offset + 1})
                        continue

                    target_topic = target_topic_override or envelope.get("original_topic")
                    raw_payload = _decode_payload(envelope.get("payload"))
                    if not target_topic or raw_payload is None:
                        print(
                            f"SKIP dlq_offset={msg.offset}: "
                            "missing original_topic or invalid base64 payload",
                            file=sys.stderr,
                        )
                        skipped += 1
                        continue

                    if dry_run:
                        print(
                            f"[DRY-RUN] Would replay dlq_offset={msg.offset} "
                            f"error_type={err_type} -> topic={target_topic} "
                            f"({len(raw_payload)} bytes)"
                        )
                        replayed += 1
                    else:
                        assert producer is not None
                        await producer.send_and_wait(
                            target_topic,
                            value=raw_payload,
                            key=msg.key,
                        )
                        commit_tp = TopicPartition(tp.topic, tp.partition)
                        await consumer.commit({commit_tp: msg.offset + 1})
                        print(
                            f"Replayed dlq_offset={msg.offset} "
                            f"error_type={err_type} -> {target_topic}"
                        )
                        replayed += 1

                    if limit is not None and seen >= limit:
                        break

        mode = "DRY-RUN" if dry_run else "REPLAY"
        print(f"\n[{mode}] seen={seen} replayed={replayed} skipped={skipped}")
        return 0
    finally:
        if producer is not None:
            await producer.stop()
        await consumer.stop()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect and replay Faultline Kafka DLQ topics.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_cmd = subparsers.add_parser("inspect", help="Inspect messages in a DLQ topic")
    inspect_cmd.add_argument(
        "--bootstrap-server",
        default="localhost:9092",
        help="Kafka bootstrap server (default: localhost:9092)",
    )
    inspect_cmd.add_argument(
        "--dlq-topic",
        default="error-events-dlq",
        help="DLQ topic to inspect (default: error-events-dlq)",
    )
    inspect_cmd.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Maximum number of messages to display (default: 20)",
    )
    inspect_cmd.add_argument(
        "--show-payload",
        action="store_true",
        help="Decode and print the original message payload",
    )
    inspect_cmd.add_argument(
        "--poll-timeout-ms",
        type=int,
        default=1500,
        help="Poll timeout in milliseconds when waiting for records (default: 1500)",
    )

    replay_cmd = subparsers.add_parser("replay", help="Replay messages from a DLQ topic")
    replay_cmd.add_argument(
        "--bootstrap-server",
        default="localhost:9092",
        help="Kafka bootstrap server (default: localhost:9092)",
    )
    replay_cmd.add_argument(
        "--dlq-topic",
        default="error-events-dlq",
        help="DLQ topic to replay from (default: error-events-dlq)",
    )
    replay_cmd.add_argument(
        "--group-id",
        default="dlq-replay",
        help="Consumer group ID for tracking replay offsets (default: dlq-replay)",
    )
    replay_cmd.add_argument(
        "--error-type",
        choices=["retries_exhausted", "permanent", "all"],
        default="retries_exhausted",
        help="Filter which DLQ error_type values to replay (default: retries_exhausted)",
    )
    replay_cmd.add_argument(
        "--target-topic",
        default=None,
        help="Optional target topic override (defaults to envelope's original_topic)",
    )
    replay_cmd.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of DLQ messages to read",
    )
    replay_cmd.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be replayed without publishing or committing offsets",
    )
    replay_cmd.add_argument(
        "--poll-timeout-ms",
        type=int,
        default=1500,
        help="Poll timeout in milliseconds when waiting for records (default: 1500)",
    )

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "inspect":
        return asyncio.run(
            inspect_dlq(
                bootstrap_servers=args.bootstrap_server,
                dlq_topic=args.dlq_topic,
                limit=args.limit,
                show_payload=args.show_payload,
                poll_timeout_ms=args.poll_timeout_ms,
            )
        )

    if args.command == "replay":
        return asyncio.run(
            replay_dlq(
                bootstrap_servers=args.bootstrap_server,
                dlq_topic=args.dlq_topic,
                group_id=args.group_id,
                error_type_filter=args.error_type,
                target_topic_override=args.target_topic,
                limit=args.limit,
                dry_run=args.dry_run,
                poll_timeout_ms=args.poll_timeout_ms,
            )
        )

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
