# Incident INC-2026-021: PostgreSQL Connection Pool Saturation in Processing

## Symptoms
- `processing` workers logged `sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached` during morning traffic peak.
- Event ingestion lag climbed to 45,000 messages and alert notifications were delayed by 12 minutes.

## Root Cause
A newly added webhook enrichment call was executed inside an open `async with session.begin():` transaction block. When the third-party webhook endpoint slowed down to 8 seconds per request, each worker held a PostgreSQL connection idle-in-transaction for the full HTTP round-trip, exhausting the pool.

## Fix
Moved the external HTTP enrichment call outside the database transaction so connections are only held during fast reads/writes, and added a 2-second timeout on the webhook client.
