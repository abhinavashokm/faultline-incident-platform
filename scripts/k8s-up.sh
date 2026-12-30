#!/usr/bin/env bash
set -euo pipefail

# One-command local k3d setup for Faultline.
# Configurable via environment variables:
#   CLUSTER_NAME   (default: faultline)
#   HOST_PORT      (default: 8080)
#   NAMESPACE      (default: faultline)
#   SKIP_BUILD     (default: 0; set to 1 to skip docker build + k3d image import)

CLUSTER_NAME="${CLUSTER_NAME:-faultline}"
HOST_PORT="${HOST_PORT:-8080}"
NAMESPACE="${NAMESPACE:-faultline}"
SKIP_BUILD="${SKIP_BUILD:-0}"
KCTX="k3d-${CLUSTER_NAME}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

ENV_SERVICES=(control-plane ingestion processing alerting investigation)
JWT_DIR="services/control-plane/keys"
JWT_PRIVATE="${JWT_DIR}/private.pem"
JWT_PUBLIC="${JWT_DIR}/public.pem"

log() { printf '\n==> %s\n' "$*"; }
warn() { printf 'WARNING: %s\n' "$*" >&2; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

read_env_value() {
  local file="$1"
  local key="$2"
  local line
  line="$(grep -E "^${key}=" "$file" 2>/dev/null | tail -n1 || true)"
  if [[ -z "$line" ]]; then
    return 0
  fi
  local val="${line#*=}"
  # Strip optional surrounding single or double quotes
  if [[ "$val" =~ ^\"(.*)\"$ ]]; then
    val="${BASH_REMATCH[1]}"
  elif [[ "$val" =~ ^\'(.*)\'$ ]]; then
    val="${BASH_REMATCH[1]}"
  fi
  printf '%s' "$val"
}

is_placeholder() {
  local val="$1"
  case "$val" in
    ""|"change-me"|"change-me-otp-secret"|"your-openai-api-key"|"<"*">"|"changeme")
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "Missing prerequisite command: $1"
}

kctl() {
  kubectl --context "$KCTX" "$@"
}

# ── 1. Prerequisites and .env validation ──────────────────────────────────────
log "Checking prerequisites"
require_cmd docker
require_cmd k3d
require_cmd kubectl
require_cmd openssl

if [[ ! "$HOST_PORT" =~ ^[0-9]+$ ]] || (( HOST_PORT < 1 || HOST_PORT > 65535 )); then
  die "HOST_PORT must be a valid TCP port (got: $HOST_PORT)"
fi

log "Validating required .env files (values are never printed)"
missing_files=()
for svc in "${ENV_SERVICES[@]}"; do
  env_file="services/${svc}/.env"
  if [[ ! -f "$env_file" ]]; then
    missing_files+=("$svc")
  fi
done

if (( ${#missing_files[@]} > 0 )); then
  printf 'ERROR: Missing required .env file(s):\n' >&2
  for svc in "${missing_files[@]}"; do
    printf '  - Copy services/%s/.env.example to services/%s/.env and fill in required values\n' "$svc" "$svc" >&2
  done
  printf '\nRequired values to fill in:\n' >&2
  printf '  - services/control-plane/.env: CONTROL_PLANE_INTERNAL_SERVICE_SECRET, CONTROL_PLANE_OTP_HMAC_SECRET\n' >&2
  printf '  - services/ingestion/.env:     CONTROL_PLANE_SERVICE_TOKEN (must match CONTROL_PLANE_INTERNAL_SERVICE_SECRET)\n' >&2
  printf '  - services/processing/.env:    INTERNAL_SERVICE_SECRET\n' >&2
  printf '  - services/alerting/.env:      ALERTING_WEBHOOK_ENCRYPTION_KEY (Fernet key)\n' >&2
  printf '  - services/investigation/.env: PROCESSING_INTERNAL_SERVICE_SECRET (must match INTERNAL_SERVICE_SECRET), INVESTIGATION_OPENAI_API_KEY (optional for startup, needed for LLM/embeddings)\n' >&2
  exit 1
fi

errors=()
check_required_key() {
  local svc="$1"
  local key="$2"
  local val
  val="$(read_env_value "services/${svc}/.env" "$key")"
  if is_placeholder "$val"; then
    errors+=("services/${svc}/.env: ${key} is missing or still set to a placeholder")
  fi
}

check_required_key control-plane CONTROL_PLANE_INTERNAL_SERVICE_SECRET
check_required_key control-plane CONTROL_PLANE_OTP_HMAC_SECRET
check_required_key ingestion CONTROL_PLANE_SERVICE_TOKEN
check_required_key processing INTERNAL_SERVICE_SECRET
check_required_key alerting ALERTING_WEBHOOK_ENCRYPTION_KEY
check_required_key investigation PROCESSING_INTERNAL_SERVICE_SECRET

cp_secret="$(read_env_value services/control-plane/.env CONTROL_PLANE_INTERNAL_SERVICE_SECRET)"
ing_token="$(read_env_value services/ingestion/.env CONTROL_PLANE_SERVICE_TOKEN)"
if [[ -n "$cp_secret" && -n "$ing_token" && "$cp_secret" != "$ing_token" ]]; then
  errors+=("Secret mismatch: control-plane CONTROL_PLANE_INTERNAL_SERVICE_SECRET must equal ingestion CONTROL_PLANE_SERVICE_TOKEN")
fi

proc_secret="$(read_env_value services/processing/.env INTERNAL_SERVICE_SECRET)"
inv_secret="$(read_env_value services/investigation/.env PROCESSING_INTERNAL_SERVICE_SECRET)"
if [[ -n "$proc_secret" && -n "$inv_secret" && "$proc_secret" != "$inv_secret" ]]; then
  errors+=("Secret mismatch: processing INTERNAL_SERVICE_SECRET must equal investigation PROCESSING_INTERNAL_SERVICE_SECRET")
fi

if (( ${#errors[@]} > 0 )); then
  printf 'ERROR: .env validation failed:\n' >&2
  for err in "${errors[@]}"; do
    printf '  - %s\n' "$err" >&2
  done
  printf '\nHow to generate values:\n' >&2
  printf '  - Random hex secret (internal secrets & OTP HMAC): openssl rand -hex 32\n' >&2
  printf '  - Fernet key (ALERTING_WEBHOOK_ENCRYPTION_KEY):    python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"\n' >&2
  printf '  - Matching pairs must have identical values:\n' >&2
  printf '      CONTROL_PLANE_INTERNAL_SERVICE_SECRET == CONTROL_PLANE_SERVICE_TOKEN\n' >&2
  printf '      INTERNAL_SERVICE_SECRET == PROCESSING_INTERNAL_SERVICE_SECRET\n' >&2
  exit 1
fi

openai_key="$(read_env_value services/investigation/.env INVESTIGATION_OPENAI_API_KEY)"
if is_placeholder "$openai_key"; then
  warn "services/investigation/.env: INVESTIGATION_OPENAI_API_KEY is unset or placeholder (knowledge seeding and AI investigations will fail until set)"
fi

# ── 2. JWT keys (generate only if missing) ────────────────────────────────────
log "Checking Control Plane JWT keys"
if [[ -f "$JWT_PRIVATE" && -f "$JWT_PUBLIC" ]]; then
  echo "JWT keys already exist in ${JWT_DIR}/ (leaving untouched)"
elif [[ -f "$JWT_PRIVATE" || -f "$JWT_PUBLIC" ]]; then
  die "Only one of ${JWT_PRIVATE} / ${JWT_PUBLIC} exists. Restore or remove the partial pair before re-running."
else
  echo "Generating RSA 2048 JWT key pair in ${JWT_DIR}/"
  mkdir -p "$JWT_DIR"
  openssl genrsa -out "$JWT_PRIVATE" 2048 >/dev/null 2>&1
  chmod 600 "$JWT_PRIVATE"
  openssl rsa -in "$JWT_PRIVATE" -pubout -out "$JWT_PUBLIC" >/dev/null 2>&1
  chmod 644 "$JWT_PUBLIC"
fi

# ── 3. k3d cluster ────────────────────────────────────────────────────────────
log "Ensuring k3d cluster '${CLUSTER_NAME}' exists (host port ${HOST_PORT} -> 80@loadbalancer)"
if k3d cluster list --no-headers 2>/dev/null | awk '{print $1}' | grep -Fxq "$CLUSTER_NAME"; then
  echo "Cluster '${CLUSTER_NAME}' already exists; ensuring it is running"
  k3d cluster start "$CLUSTER_NAME" >/dev/null 2>&1 || true
else
  k3d cluster create "$CLUSTER_NAME" -p "${HOST_PORT}:80@loadbalancer"
fi

kctl cluster-info >/dev/null 2>&1 || die "Cannot reach Kubernetes context '${KCTX}'"

# ── 4. Namespace, Secrets, and ConfigMap ──────────────────────────────────────
log "Applying namespace '${NAMESPACE}', Secrets, and ConfigMap"
kctl apply -f deploy/k8s/namespace.yaml

# Preserve existing postgres-secret on reruns so we never desync from the DB volume
if kctl -n "$NAMESPACE" get secret postgres-secret >/dev/null 2>&1; then
  echo "Secret postgres-secret already exists (leaving untouched)"
else
  pg_user="faultline"
  pg_password=""
  if [[ -f ".env" ]]; then
    env_pg_user="$(read_env_value .env POSTGRES_USER)"
    env_pg_pass="$(read_env_value .env POSTGRES_PASSWORD)"
    [[ -n "$env_pg_user" ]] && pg_user="$env_pg_user"
    if ! is_placeholder "$env_pg_pass"; then
      pg_password="$env_pg_pass"
    fi
  fi
  if [[ -z "$pg_password" ]]; then
    pg_password="$(openssl rand -hex 24)"
  fi
  kctl -n "$NAMESPACE" create secret generic postgres-secret \
    --from-literal="POSTGRES_USER=${pg_user}" \
    --from-literal="POSTGRES_PASSWORD=${pg_password}" \
    --dry-run=client -o yaml | kctl apply -f -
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

# ── 5. Build and import images ────────────────────────────────────────────────
IMAGES=(
  "faultline-migrate:dev"
  "faultline/gateway:0.1"
  "faultline-control-plane:dev"
  "faultline-ingestion:dev"
  "faultline-processing:dev"
  "faultline-alerting:dev"
  "faultline-incident:dev"
  "faultline-investigation:dev"
  "faultline-frontend:dev"
)

if [[ "$SKIP_BUILD" != "1" ]]; then
  log "Building images"
  docker build -t faultline-migrate:dev       -f deploy/migrate/Dockerfile .
  docker build -t faultline/gateway:0.1       -f services/gateway/Dockerfile .
  docker build -t faultline-control-plane:dev -f services/control-plane/Dockerfile .
  docker build -t faultline-ingestion:dev     -f services/ingestion/Dockerfile .
  docker build -t faultline-processing:dev    -f services/processing/Dockerfile .
  docker build -t faultline-alerting:dev      -f services/alerting/Dockerfile .
  docker build -t faultline-incident:dev      -f services/incident/Dockerfile .
  docker build -t faultline-investigation:dev -f services/investigation/Dockerfile .
  docker build -t faultline-frontend:dev      -f frontend/Dockerfile \
    --build-arg "NEXT_PUBLIC_API_URL=http://localhost:${HOST_PORT}" \
    frontend

  log "Importing images into k3d cluster '${CLUSTER_NAME}'"
  k3d image import -c "$CLUSTER_NAME" "${IMAGES[@]}"
else
  log "SKIP_BUILD=1; skipping docker build and image import"
fi

# ── 6. Apply infrastructure and wait ──────────────────────────────────────────
log "Applying infrastructure manifests"
kctl apply -f deploy/k8s/infra/postgres.yaml
kctl apply -f deploy/k8s/infra/redis.yaml
kctl apply -f deploy/k8s/infra/kafka.yaml
kctl apply -f deploy/k8s/infra/mailpit.yaml

kctl -n "$NAMESPACE" rollout status sts/postgres sts/kafka deploy/redis deploy/mailpit --timeout=180s

# ── 7. Run Jobs (safe to rerun: delete previous Job first) and wait ──────────
log "Running Kafka topics and database migration Jobs"
kctl -n "$NAMESPACE" delete job kafka-topics faultline-migrate --ignore-not-found --wait=true

kctl apply -f deploy/k8s/jobs/kafka-topics-job.yaml
kctl -n "$NAMESPACE" wait --for=condition=complete job/kafka-topics --timeout=120s

kctl apply -f deploy/k8s/jobs/migrate-job.yaml
kctl -n "$NAMESPACE" wait --for=condition=complete job/faultline-migrate --timeout=120s

# ── 8. Apply services and wait ────────────────────────────────────────────────
log "Applying application services"
kctl apply -f deploy/k8s/services/control-plane.yaml
kctl apply -f deploy/k8s/services/ingestion.yaml
kctl apply -f deploy/k8s/services/processing.yaml
kctl apply -f deploy/k8s/services/alerting.yaml
kctl apply -f deploy/k8s/services/incident.yaml
kctl apply -f deploy/k8s/services/investigation.yaml
kctl apply -f deploy/k8s/services/frontend.yaml
kctl apply -f deploy/k8s/services/gateway.yaml

kctl -n "$NAMESPACE" rollout status \
  deploy/control-plane \
  deploy/ingestion \
  deploy/processing-api \
  deploy/processing-worker-errors \
  deploy/processing-worker-perf \
  deploy/alerting \
  deploy/alerting-worker-alerts \
  deploy/alerting-worker-delivery \
  deploy/incident \
  deploy/investigation \
  deploy/frontend \
  deploy/gateway \
  --timeout=180s

log "Cluster '${CLUSTER_NAME}' is ready on http://localhost:${HOST_PORT}"
kctl -n "$NAMESPACE" get pods -o wide
