# Faultline Local k3d Deployment

Run the full Faultline platform (backend services + Next.js frontend) on a local k3d cluster in namespace `faultline`, exposed via the API Gateway and Ingress on `http://localhost:8080` (configurable via `K3D_PORT`).

## Prerequisites

- Docker, `k3d`, `kubectl`, and `openssl`
- At least 12 GB RAM allocated to the VM/host running k3d
- Local `.env` files created from each service's `.env.example` (never commit real secrets):
  - `services/control-plane/.env`
  - `services/ingestion/.env`
  - `services/processing/.env`
  - `services/alerting/.env`
  - `services/investigation/.env`
  - (`incident` uses explicit env vars in `services/incident.yaml` and needs no `.env` file)
- Matching internal service secrets:
  - `control-plane` `CONTROL_PLANE_INTERNAL_SERVICE_SECRET` == `ingestion` `CONTROL_PLANE_SERVICE_TOKEN`
  - `processing` `INTERNAL_SERVICE_SECRET` == `investigation` `PROCESSING_INTERNAL_SERVICE_SECRET`
- Valid values set in `services/alerting/.env` (`ALERTING_WEBHOOK_ENCRYPTION_KEY`) and `services/control-plane/.env` (`CONTROL_PLANE_OTP_HMAC_SECRET`). Set `INVESTIGATION_OPENAI_API_KEY` in `services/investigation/.env` if running knowledge seeding or LLM investigations.
  - Generate hex secrets (`CONTROL_PLANE_INTERNAL_SERVICE_SECRET`, `CONTROL_PLANE_SERVICE_TOKEN`, `CONTROL_PLANE_OTP_HMAC_SECRET`, `INTERNAL_SERVICE_SECRET`, `PROCESSING_INTERNAL_SERVICE_SECRET`): `openssl rand -hex 32`
  - Generate Fernet key (`ALERTING_WEBHOOK_ENCRYPTION_KEY`): `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
- Optional: root `.env` containing `POSTGRES_USER` and `POSTGRES_PASSWORD`. If omitted when creating a new cluster, `scripts/k8s-up.sh` generates a random password and stores it in `postgres-secret` (never overwriting an existing secret).
- RSA JWT key pair in `services/control-plane/keys/` (`private.pem`, `public.pem`). `scripts/k8s-up.sh` generates one only if both files are missing.

## Quick start (one command)

```bash
make k8s-up
```

Custom cluster name and host port:

```bash
make k8s-up K3D_CLUSTER=faultline-fresh K3D_PORT=8080
```

Or invoke the script directly:

```bash
CLUSTER_NAME=faultline HOST_PORT=8080 ./scripts/k8s-up.sh
```

`scripts/k8s-up.sh` is safe to run more than once:

1. Checks prerequisites (`docker`, `k3d`, `kubectl`, `openssl`) and validates required `.env` files and matching internal secrets without printing values.
2. Generates RSA JWT keys in `services/control-plane/keys/` only if missing.
3. Creates the k3d cluster (or starts it if it already exists).
4. Creates/applies the `faultline` namespace, Secrets, and `postgres-init` ConfigMap (preserving an existing `postgres-secret`).
5. Builds and imports all images into k3d, including `faultline/gateway:0.1` and `faultline-frontend:dev` (with `NEXT_PUBLIC_API_URL=http://localhost:${HOST_PORT}`). Set `SKIP_BUILD=1` to skip rebuilds.
6. Applies infra (`postgres`, `redis`, `kafka`, `mailpit`) and waits for rollouts.
7. Deletes any previous `kafka-topics` and `faultline-migrate` Jobs, re-applies them, and waits for completion.
8. Applies all application services (`control-plane`, `ingestion`, `processing`, `alerting`, `incident`, `investigation`, `frontend`, `gateway`) and waits for rollouts.

Tear down the cluster:

```bash
make k8s-down
# or with a custom name:
make k8s-down K3D_CLUSTER=faultline-fresh
```

## Seeding the investigation knowledge base

The `faultline-investigation:dev` image includes `/app/scripts/seed_knowledge.py` and `/app/seed_data/knowledge/`. After creating a workspace and project, seed its sample runbooks and resolved incidents:

```bash
kubectl --context k3d-faultline -n faultline exec deploy/investigation -- \
  python3 /app/scripts/seed_knowledge.py \
  --workspace-id <WORKSPACE_UUID> \
  --project-id <PROJECT_UUID> \
  --seed-dir /app/seed_data/knowledge
```

> Note: Seeding calls the configured embedding provider (OpenAI `text-embedding-3-small` by default), so `INVESTIGATION_OPENAI_API_KEY` must be configured in `services/investigation/.env`.

## Service and Worker Topology

| Manifest | Deployments | Service (Port) | Role / Notes |
| --- | --- | --- | --- |
| `services/control-plane.yaml` | `control-plane` | `control-plane:8000` | Mounts `control-plane-jwt-keys`; DSN host `localhost:8080` |
| `services/ingestion.yaml` | `ingestion` | `ingestion:8001` | Readiness `/readyz` (Kafka + Redis), liveness `/healthz` |
| `services/processing.yaml` | `processing-api`, `processing-worker-errors`, `processing-worker-perf` | `processing-api:8002` | Workers set `ROLE=errors` / `ROLE=perf`; API ignores `ROLE` |
| `services/alerting.yaml` | `alerting`, `alerting-worker-alerts`, `alerting-worker-delivery` | `alerting:8003` | Workers set `ROLE=alerts` / `ROLE=delivery`; API ignores `ROLE` |
| `services/incident.yaml` | `incident` | `incident:8004` | No `.env` file needed; explicit env only |
| `services/investigation.yaml` | `investigation` | `investigation:8005` | In-process worker enabled; includes `/app/scripts/seed_knowledge.py` and `/app/seed_data/knowledge/` |
| `services/frontend.yaml` | `frontend` | `frontend:3000` | Next.js production build served on `/` |
| `services/gateway.yaml` | `gateway` | `gateway:8000` + Ingress | Routes `/api`, `/health`, `/.well-known` to gateway and `/` to frontend; image `faultline/gateway:0.1` |

All pods set `enableServiceLinks: false` to prevent Kubernetes from injecting `<SERVICE>_PORT_*` env vars that collide with `pydantic-settings`.

## Verify

```bash
# Gateway health and upstream checks (control-plane, ingestion, processing)
curl -sS http://localhost:8080/health
curl -sS http://localhost:8080/health/upstreams

# Frontend responds on /
curl -sSI http://localhost:8080/

# Direct health checks for services not included in /health/upstreams
kubectl --context k3d-faultline -n faultline exec deploy/alerting -- curl -sS http://localhost:8003/health
kubectl --context k3d-faultline -n faultline exec deploy/incident -- python -c "from urllib.request import urlopen; print(urlopen('http://localhost:8004/health').read().decode())"
kubectl --context k3d-faultline -n faultline exec deploy/investigation -- python -c "from urllib.request import urlopen; print(urlopen('http://localhost:8005/readyz').read().decode())"

# Kafka consumer groups and lag
kubectl --context k3d-faultline -n faultline exec kafka-0 -- /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server kafka:9092 --describe --all-groups

# Access Mailpit web UI (in another terminal)
kubectl --context k3d-faultline -n faultline port-forward svc/mailpit 8025:8025
# Open http://localhost:8025
```
