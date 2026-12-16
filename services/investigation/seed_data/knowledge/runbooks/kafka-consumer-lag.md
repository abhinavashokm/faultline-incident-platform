# Runbook: Kafka Consumer Lag

## Overview
Use this runbook when Kafka consumer group lag grows continuously and event processing falls behind real-time traffic.

## Symptoms
- `kafka_consumergroup_lag` increases steadily across one or more partitions.
- Downstream state (alerts, incidents, notifications) is delayed relative to ingestion timestamps.
- Consumer logs show repeated rebalance warnings (`CommitFailedException` / `RebalanceInProgress`) or slow batch processing.

## Diagnostic Steps
1. Check lag per topic and partition to see whether lag is uniform or skewed to a single hot partition.
2. Inspect consumer pod count vs. topic partition count (more consumers than partitions leaves pods idle).
3. Check consumer logs for slow downstream DB/HTTP calls, poison-pill messages, or frequent group rebalances.

## Mitigation
1. Scale consumer replicas up to the topic's partition count if consumers are healthy but CPU/IO-bound.
2. Fix or skip poison-pill messages causing continuous retry loops without committing offsets.
3. Tune `max_poll_interval_ms` or batch size if processing time exceeds the poll interval and triggers rebalances.
