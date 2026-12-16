# Runbook: Slow Endpoint

## Overview
Use this runbook when an HTTP endpoint breaches its latency SLO (elevated p95/p99 response times) without a corresponding spike in 5xx errors.

## Symptoms
- Prometheus `http_request_duration_seconds` p95/p99 latency exceeds alert threshold.
- Upstream callers report request timeouts while the service remains healthy on `/healthz`.

## Diagnostic Steps
1. Identify the affected route, HTTP method, and whether latency is uniform or concentrated in specific workspaces/tenants.
2. Check database query timings for N+1 queries or sequential table scans (`EXPLAIN (ANALYZE, BUFFERS)`).
3. Inspect downstream dependencies (Redis, Kafka producers, external APIs) for increased response times or retries.
4. Check pod CPU throttling and event-loop lag (blocking synchronous I/O inside `async def` handlers).

## Mitigation
1. Roll back recent query or handler changes if latency started immediately after a deploy.
2. Add missing indexes or batch N+1 queries; move heavy synchronous work off the async event loop.
3. Apply rate limiting or circuit breaking if a single tenant or downstream dependency is saturating workers.
