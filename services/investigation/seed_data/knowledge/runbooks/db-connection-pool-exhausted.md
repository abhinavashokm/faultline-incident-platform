# Runbook: DB Connection Pool Exhausted

## Overview
Use this runbook when services report `TimeoutError` acquiring a PostgreSQL connection, `QueuePool limit of size X overflow Y reached`, or elevated p99 database wait times.

## Symptoms
- Application logs show `sqlalchemy.exc.TimeoutError: QueuePool limit ... reached, connection timed out`.
- HTTP 500/503 spikes on database-backed endpoints while CPU on the app pods remains low.
- `pg_stat_activity` shows active/idle-in-transaction connections near `max_connections`.

## Diagnostic Steps
1. Check pool saturation metrics (`db_pool_checked_out`, `db_pool_overflow`) and compare against `DB_POOL_SIZE` and `DB_MAX_OVERFLOW`.
2. Inspect `pg_stat_activity` for long-running queries or `idle in transaction` sessions:
   ```sql
   SELECT pid, state, now() - query_start AS duration, left(query, 120)
   FROM pg_stat_activity
   WHERE state <> 'idle'
   ORDER BY duration DESC;
   ```
3. Check recent deployments for missing `async with session:` / `session.close()` blocks or external HTTP calls held inside a DB transaction.

## Mitigation
1. Terminate stuck `idle in transaction` backends if safe (`SELECT pg_terminate_backend(pid);`).
2. Roll back any recent release that introduced unclosed transactions or slow unindexed queries.
3. Temporarily increase `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` only if PostgreSQL `max_connections` has headroom.
