# Runbook: Redis Unavailable

## Overview
Use this runbook when services fail to connect to Redis or report Redis timeouts, connection resets, or OOM errors.

## Symptoms
- Logs show `redis.exceptions.ConnectionError`, `TimeoutError`, or `OOM command not allowed when used memory > 'maxmemory'`.
- Cache hit rate drops to 0%, causing increased load on PostgreSQL.
- Rate limiting, session lookup, or background job queues stall.

## Diagnostic Steps
1. Verify Redis process health, `INFO memory`, and `INFO clients` (`connected_clients`, `blocked_clients`).
2. Check whether `used_memory` hit `maxmemory` and whether eviction policy (`maxmemory-policy`) is rejecting writes.
3. Check network connectivity, DNS resolution, and security group/TLS changes between app pods and Redis.

## Mitigation
1. If Redis is down or restarting, restore the Redis instance or fail over to the replica.
2. If `maxmemory` is full, flush non-critical cache keys or raise `maxmemory` / adjust TTLs.
3. Ensure application code degrades gracefully on cache misses without overwhelming PostgreSQL.
