# Faultline Local k3d Deployment

Run the full Faultline backend on a local k3d cluster (`faultline`) in namespace `faultline`, exposed via the API Gateway on `http://localhost:8080`.

## Prerequisites

- Docker, `k3d`, and `kubectl`
- At least 12 GB RAM allocated to the VM/host running k3d
- Local `.env` files created from each service's `.env.example` (never commit real secrets):
  - `services/control-plane/.env`
  - `services/ingestion/.env`
  - `services/processing/.env`
  - `services/alerting/.env`
  - `services/investigation/.env`
  - (`incident` uses explicit env vars in `services/incident.yaml` and needs no `.env` file)
- RSA JWT key pair in `services/control-plane/keys/` (`private.pem`, `public.pem`)
- Matching internal service secrets:
  - `control-plane` `CONTROL_PLANE_INTERNAL_SERVICE_SECRET` == `ingestion` `CONTROL_PLANE_SERVICE_TOKEN`
  - `processing` `INTERNAL_SERVICE_SECRET` == `investigation` `PROCESSING_INTERNAL_SERVICE_SECRET`
- Valid values set in `services/alerting/.env` (`ALERTING_WEBHOOK_ENCRYPTION_KEY`) and `services/investigation/.env` (`INVESTIGATION_OPENAI_API_KEY` if running LLM/embedding investigations)

## 1. Create the cluster and namespace

```bash
k3d cluster create faultline -p "8080:80@loadbalancer"
kubectl config use-context k3d-faultline
kubectl apply -f deploy/k8s/namespace.yaml
```

## 2. Create Secrets and ConfigMaps (no real values in git)

```bash
# Postgres credentials
kubectl -n faultline create secret generic postgres-secret \
  --from-literal=POSTGRES_USER=faultline \
  --from-literal=POSTGRES_PASSWORD='<choose-a-password>' \
  --dry-run=client -o yaml | kubectl apply -f -

# Postgres database init script
kubectl -n faultline create configmap postgres-init \
  --from-file=init.sql=deploy/postgres/init.sql \
  --dry-run=client -o yaml | kubectl apply -f -

# Control Plane JWT keys
kubectl -n faultline create secret generic control-plane-jwt-keys \
  --from-file=private.pem=services/control-plane/keys/private.pem \
  --from-file=public.pem=services/control-plane/keys/public.pem \
  --dry-run=client -o yaml | kubectl apply -f -

# Service .env Secrets
for svc in control-plane ingestion processing alerting investigation; do
  kubectl -n faultline create secret generic "${svc}-env" \
    --from-env-file="services/${svc}/.env" \
    --dry-run=client -o yaml | kubectl apply -f -
done
```

Explicit `env:` entries in each Deployment override `localhost` addresses with in-cluster Kubernetes Service names and pull the DB password from `postgres-secret`.

## 3. Build and import images

Run all builds from the repository root:

```bash
docker build -t faultline-migrate:dev       -f deploy/migrate/Dockerfile .
docker build -t faultline/gateway:0.1       -f services/gateway/Dockerfile .
docker build -t faultline-control-plane:dev -f services/control-plane/Dockerfile .
docker build -t faultline-ingestion:dev     -f services/ingestion/Dockerfile .
docker build -t faultline-processing:dev    -f services/processing/Dockerfile .
docker build -t faultline-alerting:dev      -f services/alerting/Dockerfile .
docker build -t faultline-incident:dev      -f services/incident/Dockerfile .
docker build -t faultline-investigation:dev -f services/investigation/Dockerfile .

k3d image import -c faultline \
  faultline-migrate:dev \
  faultline/gateway:0.1 \
  faultline-control-plane:dev \
  faultline-ingestion:dev \
  faultline-processing:dev \
  faultline-alerting:dev \
  faultline-incident:dev \
  faultline-investigation:dev
```

## 4. Deploy infrastructure and Jobs

Apply infrastructure first and wait until all StatefulSets and Deployments are ready before creating the Jobs:

```bash
kubectl apply -f deploy/k8s/infra/postgres.yaml
kubectl apply -f deploy/k8s/infra/redis.yaml
kubectl apply -f deploy/k8s/infra/kafka.yaml
kubectl apply -f deploy/k8s/infra/mailpit.yaml

kubectl -n faultline rollout status sts/postgres sts/kafka deploy/redis deploy/mailpit --timeout=180s

kubectl apply -f deploy/k8s/jobs/kafka-topics-job.yaml
kubectl apply -f deploy/k8s/jobs/migrate-job.yaml

kubectl -n faultline wait --for=condition=complete job/kafka-topics --timeout=120s
kubectl -n faultline wait --for=condition=complete job/faultline-migrate --timeout=120s
```

## 5. Deploy application services

Only apply services after `job/kafka-topics` and `job/faultline-migrate` have completed:

```bash
kubectl apply -f deploy/k8s/services/control-plane.yaml
kubectl apply -f deploy/k8s/services/ingestion.yaml
kubectl apply -f deploy/k8s/services/processing.yaml
kubectl apply -f deploy/k8s/services/alerting.yaml
kubectl apply -f deploy/k8s/services/incident.yaml
kubectl apply -f deploy/k8s/services/investigation.yaml
kubectl apply -f deploy/k8s/services/gateway.yaml
```

Wait for all deployments:

```bash
kubectl -n faultline get pods -o wide
```

## Service and Worker Topology

| Manifest | Deployments | Service (Port) | Role / Notes |
| --- | --- | --- | --- |
| `services/control-plane.yaml` | `control-plane` | `control-plane:8000` | Mounts `control-plane-jwt-keys`; DSN host `localhost:8080` |
| `services/ingestion.yaml` | `ingestion` | `ingestion:8001` | Readiness `/readyz` (Kafka + Redis), liveness `/healthz` |
| `services/processing.yaml` | `processing-api`, `processing-worker-errors`, `processing-worker-perf` | `processing-api:8002` | Workers set `ROLE=errors` / `ROLE=perf`; API ignores `ROLE` |
| `services/alerting.yaml` | `alerting`, `alerting-worker-alerts`, `alerting-worker-delivery` | `alerting:8003` | Workers set `ROLE=alerts` / `ROLE=delivery`; API ignores `ROLE` |
| `services/incident.yaml` | `incident` | `incident:8004` | No `.env` file needed; explicit env only |
| `services/investigation.yaml` | `investigation` | `investigation:8005` | In-process worker enabled (`INVESTIGATION_WORKER_ENABLED=true` default); readiness `/readyz` |
| `services/gateway.yaml` | `gateway` | `gateway:8000` + Ingress `/` | Redis rate limiting (`redis://redis:6379/0`) |

All pods set `enableServiceLinks: false` to prevent Kubernetes from injecting `<SERVICE>_PORT_*` env vars that collide with `pydantic-settings`.

## 6. Verify

```bash
# Gateway health and upstream checks (control-plane, ingestion, processing)
curl -sS http://localhost:8080/health
curl -sS http://localhost:8080/health/upstreams

# Direct health checks for services not included in /health/upstreams
kubectl -n faultline exec deploy/alerting -- curl -sS http://localhost:8003/health
kubectl -n faultline exec deploy/incident -- python -c "from urllib.request import urlopen; print(urlopen('http://localhost:8004/health').read().decode())"
kubectl -n faultline exec deploy/investigation -- python -c "from urllib.request import urlopen; print(urlopen('http://localhost:8005/readyz').read().decode())"

# Kafka consumer groups and lag
kubectl -n faultline exec kafka-0 -- /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server kafka:9092 --describe --all-groups

# Access Mailpit web UI (in another terminal)
kubectl -n faultline port-forward svc/mailpit 8025:8025
# Open http://localhost:8025
```
