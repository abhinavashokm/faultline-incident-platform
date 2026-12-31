# Architecture

Faultline uses a Python SDK, a Next.js dashboard, FastAPI services, Kafka, Redis, and PostgreSQL (with `pgvector`). Compose runs a shared PostgreSQL server with separate databases for the Control Plane, Processing, Alerting, Incident, and Investigation services. Each service owns its data and migrations.

```mermaid
flowchart LR
    SDK[Python SDK] --> Gateway
    UI[Next.js dashboard] --> Gateway
    Gateway --> Control[Control Plane]
    Gateway --> Ingest[Ingestion]
    Gateway --> API[Processing API]
    Gateway --> Alerts[Alerting API]
    Gateway --> Incident[Incident API]
    Gateway --> Investigation[Investigation API]
    Ingest -->|Resolve project key| Control
    Ingest -->|error-events| Errors[Error worker]
    Ingest -->|performance-metrics| Perf[Performance worker]
    Errors --> ProcessingDB[(Processing database)]
    Perf --> ProcessingDB
    API --> ProcessingDB
    Errors -->|issue.created on issue-events| Eval[Alert evaluation worker]
    Eval --> AlertDB[(Alerting database)]
    Alerts --> AlertDB
    AlertDB --> Delivery[Delivery worker]
    Control --> ControlDB[(Control Plane database)]
    Incident -->|HTTP/REST| Control
    Incident -->|HTTP/REST| API
    Incident --> IncidentDB[(Incident database)]
    Investigation -->|HTTP/REST| API
    Investigation --> InvestigationDB[(Investigation database / pgvector)]
```

The labeled telemetry and issue streams run through Kafka. The gateway forwards HTTP requests. Ingestion validates SDK project keys through the Control Plane's internal API and uses Redis to cache resolutions. Processing owns grouped issues, occurrences, and metric buckets. Alerting owns rule evaluation, notification channels, and delivery state. Incident manages incident records, issue links, and status timelines. Investigation runs RAG-backed LLM analysis over live Processing evidence, runbooks, and resolved-incident solutions stored in `pgvector`.

External MCP integrations (Grafana Loki, Prometheus, GitHub) and human-approved remediation / rollback execution are not implemented yet.

## Tenant boundaries

Dashboard APIs verify access tokens locally using the shared auth package and verification keys issued by the Control Plane. The verified token's `workspace_id` determines the active tenant. Services scope project and resource queries to that workspace and return `404` for resources outside it. Workspace switching (`POST /api/v1/auth/switch-workspace`) is not implemented yet. SDK telemetry derives its project and workspace from the resolved project key.

See [user authentication](architecture/user-auth.md), [ingestion authentication](architecture/ingestion-auth.md), [histogram versioning](architecture/histogram-versioning.md), and [investigation RAG](architecture/investigation-rag.md).

## Kafka and failure behavior

- Consumers use at-least-once delivery. They commit offsets after successful processing and let transient failures propagate for redelivery. Permanent message failures are routed to dead-letter queue topics (`error-events-dlq`, `performance-metrics-dlq`, `issue-events-dlq`).
- The error worker groups events by project and fingerprint. It inserts occurrences using the event ID for deduplication and increments the issue count only for a new occurrence.
- The error worker publishes `issue.created` after the database transaction commits. If publication fails after retries, the issue remains stored and alerting may miss the event. The two writes have separate failure boundaries.
- See the [event contracts](events.md) and [verification checks](verification.md) for the corresponding code and test paths.
