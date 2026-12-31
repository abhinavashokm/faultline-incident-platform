#!/usr/bin/env bash
set -euo pipefail

# Deploy Faultline to k3s installed directly on a VM.
#   PUBLIC_URL  (required, e.g. http://203.0.113.10)
#   NAMESPACE   (default: faultline)
#   SKIP_BUILD  (default: 0)

PUBLIC_URL="${PUBLIC_URL:-}"
NAMESPACE="${NAMESPACE:-faultline}"
SKIP_BUILD="${SKIP_BUILD:-0}"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"

cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

ENV_SERVICES=(control-plane ingestion processing alerting investigation)
JWT_DIR="services/control-plane/keys"
JWT_PRIVATE="${JWT_DIR}/private.pem"
JWT_PUBLIC="${JWT_DIR}/public.pem"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
kctl() { kubectl "$@"; }

read_env_value() {
  local line val
  line="$(grep -E "^$2=" "$1" 2>/dev/null | tail -n1 || true)"
  val="${line#*=}"
  val="${val%\"}"; val="${val#\"}"
  val="${val%\'}"; val="${val#\'}"
  printf '%s' "$val"
}

is_placeholder() {
  case "$1" in
    ""|change-me|change-me-otp-secret|your-openai-api-key|changeme|"<"*">") return 0 ;;
    *) return 1 ;;
  esac
}

# 1. Checks
log "Checking prerequisites"
for cmd in docker kubectl k3s openssl; do
  command -v "$cmd" >/dev/null 2>&1 || die "Missing command: $cmd"
done
[[ "$PUBLIC_URL" =~ ^https?://[^/]+$ ]] || die "Set PUBLIC_URL, e.g. http://<public-ip> (no trailing slash)"

for svc in "${ENV_SERVICES[@]}"; do
  [[ -f "services/${svc}/.env" ]] || die "Missing services/${svc}/.env"
done

require_key() {
  if is_placeholder "$(read_env_value "services/$1/.env" "$2")"; then
    die "services/$1/.env: $2 is missing or a placeholder"
  fi
}
require_key control-plane CONTROL_PLANE_INTERNAL_SERVICE_SECRET
require_key control-plane CONTROL_PLANE_OTP_HMAC_SECRET
require_key ingestion CONTROL_PLANE_SERVICE_TOKEN
require_key processing INTERNAL_SERVICE_SECRET
require_key alerting ALERTING_WEBHOOK_ENCRYPTION_KEY
require_key investigation PROCESSING_INTERNAL_SERVICE_SECRET

[[ "$(read_env_value services/control-plane/.env CONTROL_PLANE_INTERNAL_SERVICE_SECRET)" == \
   "$(read_env_value services/ingestion/.env CONTROL_PLANE_SERVICE_TOKEN)" ]] \
  || die "control-plane and ingestion service secrets do not match"
[[ "$(read_env_value services/processing/.env INTERNAL_SERVICE_SECRET)" == \
   "$(read_env_value services/investigation/.env PROCESSING_INTERNAL_SERVICE_SECRET)" ]] \
  || die "processing and investigation service secrets do not match"

if is_placeholder "$(read_env_value services/investigation/.env INVESTIGATION_OPENAI_API_KEY)"; then
  echo "WARNING: no OpenAI key, so AI investigations will fail" >&2
fi

# 2. JWT keys
if [[ ! -f "$JWT_PRIVATE" && ! -f "$JWT_PUBLIC" ]]; then
  log "Generating JWT keys"
  mkdir -p "$JWT_DIR"
  openssl genrsa -out "$JWT_PRIVATE" 2048 >/dev/null 2>&1
  chmod 600 "$JWT_PRIVATE"
  openssl rsa -in "$JWT_PRIVATE" -pubout -out "$JWT_PUBLIC" >/dev/null 2>&1
fi
[[ -f "$JWT_PRIVATE" && -f "$JWT_PUBLIC" ]] || die "Only one JWT key exists in $JWT_DIR"

# 3. Namespace, Secrets, ConfigMap
log "Applying namespace, Secrets and ConfigMap"
kctl apply -f deploy/k8s/namespace.yaml

if ! kctl -n "$NAMESPACE" get secret postgres-secret >/dev/null 2>&1; then
  pg_user="$(read_env_value .env POSTGRES_USER)"
  pg_password="$(read_env_value .env POSTGRES_PASSWORD)"
  if is_placeholder "$pg_password"; then
    pg_password="$(openssl rand -hex 24)"
  fi
  kctl -n "$NAMESPACE" create secret generic postgres-secret \
    --from-literal="POSTGRES_USER=${pg_user:-faultline}" \
    --from-literal="POSTGRES_PASSWORD=${pg_password}"
fi

kctl -n "$NAMESPACE" create configmap postgres-init \
  --from-file=init.sql=deploy/postgres/init.sql \
  --dry-run=client -o yaml | kctl apply -f -

kctl -n "$NAMESPACE" create secret generic control-plane-jwt-keys \
  --from-file="private.pem=${JWT_PRIVATE}" \
  --from-file="public.pem=${JWT_PUBLIC}" \
  --dry-run=client -o yaml | kctl apply -f -

for svc in "${ENV_SERVICES[@]}"; do
  kctl -n "$NAMESPACE" create secret generic "${svc}-env" \
    --from-env-file="services/${svc}/.env" \
    --dry-run=client -o yaml | kctl apply -f -
done

# 4. Build and import images
if [[ "$SKIP_BUILD" != "1" ]]; then
  log "Building images"
  sudo docker build -t faultline-migrate:dev -f deploy/migrate/Dockerfile .
  sudo docker build -t faultline/gateway:0.1 -f services/gateway/Dockerfile .
  for svc in control-plane ingestion processing alerting incident investigation; do
    sudo docker build -t "faultline-${svc}:dev" -f "services/${svc}/Dockerfile" .
  done
  sudo docker build -t faultline-frontend:dev -f frontend/Dockerfile \
    --build-arg "NEXT_PUBLIC_API_URL=${PUBLIC_URL}" frontend

  log "Importing images into k3s"
  sudo docker save \
    faultline-migrate:dev faultline/gateway:0.1 \
    faultline-control-plane:dev faultline-ingestion:dev faultline-processing:dev \
    faultline-alerting:dev faultline-incident:dev faultline-investigation:dev \
    faultline-frontend:dev | sudo k3s ctr images import -
fi

# 5. Infrastructure
log "Applying infrastructure"
for name in postgres redis kafka mailpit; do
  kctl apply -f "deploy/k8s/infra/${name}.yaml"
done
for res in sts/postgres sts/kafka deploy/redis deploy/mailpit; do
  kctl -n "$NAMESPACE" rollout status "$res" --timeout=300s
done

# 6. Jobs
log "Running Kafka topics and migration Jobs"
kctl -n "$NAMESPACE" delete job kafka-topics faultline-migrate --ignore-not-found --wait=true
kctl apply -f deploy/k8s/jobs/kafka-topics-job.yaml
kctl -n "$NAMESPACE" wait --for=condition=complete job/kafka-topics --timeout=180s
kctl apply -f deploy/k8s/jobs/migrate-job.yaml
kctl -n "$NAMESPACE" wait --for=condition=complete job/faultline-migrate --timeout=180s

# 7. Services
log "Applying services"
for name in control-plane ingestion processing alerting incident investigation frontend gateway; do
  kctl apply -f "deploy/k8s/services/${name}.yaml"
done

DEPLOYS=(control-plane ingestion processing-api processing-worker-errors
  processing-worker-perf alerting alerting-worker-alerts alerting-worker-delivery
  incident investigation frontend gateway)

# Restart so rebuilt images and changed Secrets are picked up
for d in "${DEPLOYS[@]}"; do
  kctl -n "$NAMESPACE" rollout restart "deploy/$d"
done
for d in "${DEPLOYS[@]}"; do
  kctl -n "$NAMESPACE" rollout status "deploy/$d" --timeout=300s
done

log "Ready on ${PUBLIC_URL}"
kctl -n "$NAMESPACE" get pods
