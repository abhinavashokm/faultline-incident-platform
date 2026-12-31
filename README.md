# Faultline

Faultline is a multi-tenant error tracking, alerting, and incident response platform. A Python SDK sends application exceptions and endpoint telemetry to an ingestion API. Kafka workers group related exceptions into issues and aggregate performance metrics for a Next.js dashboard. Alerting evaluates newly created issues against project rules and queues notifications.

The repository includes the Python SDK, API Gateway, Control Plane, Ingestion, Processing, Alerting, Incident, and Investigation services. Automated remediation (GitHub rollback triggers, human-approved action execution), `regression-events` streaming, and external MCP integrations (Grafana Loki, Prometheus, GitHub) are not implemented yet.

## System Architecture

```mermaid
flowchart LR
    subgraph Clients["Clients"]
        direction TB
        Frontend["Next.js Frontend"]
        SDK["Python SDK (faultline-client)"]
    end

    subgraph EdgeInfra["Edge & Shared Infrastructure"]
        direction TB
        Gateway["API Gateway"]
        Redis[("Redis")]
        Kafka[["Apache Kafka"]]
    end

    subgraph Microservices["Microservices"]
        direction TB
        ControlPlane["Control Plane Service"]
        Ingestion["Ingestion Service"]
        Processing["Processing Service (Errors & Perf)"]
        Alerting["Alerting & Notification Service"]
        Incident["Incident Service"]
        Investigation["Investigation / AI Service"]
    end

    subgraph Databases["Service Databases"]
        direction TB
        ControlPlaneDB[("Control Plane DB")]
        ProcessingDB[("Processing DB")]
        AlertingDB[("Alerting DB + Outbox")]
        IncidentDB[("Incident DB")]
        InvestigationDB[("Investigation DB (pgvector)")]
    end

    subgraph External["External Systems"]
        direction TB
        Notify["Email / Webhooks"]
        GitHub["GitHub & GitHub Actions [Not Implemented]"]
        Obs["Grafana Loki & Prometheus [Not Implemented]"]
        LLM["LLM & Embedding Provider (OpenAI)"]
    end

    %% Client & Edge Flows
    Frontend -->|HTTP/REST| Gateway
    Gateway --> Redis
    Gateway -->|HTTP/REST| ControlPlane
    Gateway -->|HTTP/REST| Ingestion
    Gateway -->|HTTP/REST| Processing
    Gateway -->|HTTP/REST| Alerting
    Gateway -->|HTTP/REST| Incident
    Gateway -->|HTTP/REST| Investigation

    SDK -->|Telemetry + DSN| Ingestion
    Ingestion --> Redis
    Ingestion -->|Resolve project key| ControlPlane

    %% Kafka Async Event Flows
    Ingestion -->|Publish: error-events, performance-metrics| Kafka
    Kafka -->|Consume: error-events, performance-metrics| Processing
    Processing -->|Publish: issue-events| Kafka
    Kafka -->|Consume: issue-events| Alerting

    %% Service-to-DB
    ControlPlane <-->|Read/Write| ControlPlaneDB
    Processing <-->|Read/Write| ProcessingDB
    Alerting <-->|Read/Write| AlertingDB
    Incident <-->|Read/Write| IncidentDB
    Investigation <-->|Read/Write| InvestigationDB

    %% Service & External Integrations
    Alerting -->|Deliver| Notify
    Incident -->|HTTP/REST| ControlPlane
    Incident -->|HTTP/REST| Processing
    Incident -.->|"Trigger Rollback (Not Implemented)"| GitHub
    Investigation -->|HTTP/REST| Processing
    Investigation -.->|"MCP: Logs & Metrics (Not Implemented)"| Obs
    Investigation -.->|"MCP: Commits & Diffs (Not Implemented)"| GitHub
    Investigation -->|Analysis & Embeddings| LLM

    style GitHub stroke-dasharray: 5 5
    style Obs stroke-dasharray: 5 5
```

## Try the SDK-to-issue flow

1. Follow the [local setup guide](docs/docker.md), then run `make up` and `make ps`.
2. Open the dashboard at <http://localhost:3000>, sign up, and use [Mailpit](http://localhost:8025) to retrieve the verification code. Create a project and open its SDK setup page to get the project API key.
3. From the repo root in a Python 3.12 virtual environment, install the SDK and send an exception. Replace `PROJECT_API_KEY` with the key from your project.

   ```bash
   python -m pip install -e sdk/python
   FAULTLINE_DSN='http://PROJECT_API_KEY@localhost:8000' python - <<'PY'
   import os

   import faultline

   faultline.init(dsn=os.environ["FAULTLINE_DSN"], environment="development")
   try:
       raise RuntimeError("Faultline quickstart error")
   except RuntimeError as exc:
       faultline.capture_exception(exc)
   finally:
       faultline.flush(timeout=10.0)
       faultline.close()
   PY
   ```

4. Open the project's **Issues** view and look for `Faultline quickstart error`. Allow time for the processing worker to consume the event. Run the same snippet again and refresh to see a second occurrence grouped under the same issue.

## Documentation

- [Architecture](docs/architecture.md) explains the service boundaries, tenant checks, and Kafka failure behavior.
- [Local setup and API docs](docs/docker.md) covers Compose, keys, migrations, and local service URLs.
- [Kafka event contracts](docs/events.md) lists producers, consumers, partition keys, and schemas.
- [Verification](docs/verification.md) covers replay, offset handling, and tenant isolation checks.
- [Python SDK](sdk/python/README.md) covers SDK configuration and ASGI integration.
