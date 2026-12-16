# Incident INC-2026-033: Elevated API Latency from Redis Key Eviction

## Symptoms
- `GET /api/v1/projects` p99 latency jumped from 45ms to 1,400ms across all workspaces.
- Redis `evicted_keys` counter climbed rapidly and cache hit ratio dropped from 94% to 12%, pushing heavy read load onto PostgreSQL.

## Root Cause
A bulk import job cached unbounded raw event payloads in Redis without a TTL (`EX`), filling `maxmemory` and triggering `allkeys-lru` evictions of hot project-metadata keys.

## Fix
Flushed the un-expiring import cache prefix, added a mandatory 300-second TTL to bulk import cache entries, and increased Redis `maxmemory` headroom from 2GB to 4GB.
