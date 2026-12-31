#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

marker=.secrets-set
if [ -f "$marker" ]; then
  echo "Secrets already set. Delete $marker only if you want to rotate them."
  exit 1
fi

files=(services/*/.env)
names=(CONTROL_PLANE_INTERNAL_SERVICE_SECRET CONTROL_PLANE_SERVICE_TOKEN
  INTERNAL_SERVICE_SECRET PROCESSING_INTERNAL_SERVICE_SECRET
  CONTROL_PLANE_OTP_HMAC_SECRET ALERTING_WEBHOOK_ENCRYPTION_KEY)

for name in "${names[@]}"; do
  grep -q "^$name=" "${files[@]}" || { echo "Missing: $name"; exit 1; }
done

set_var() { sed -i "s|^$1=.*|$1=$2|" "${files[@]}"; }

a=$(openssl rand -hex 32)
set_var CONTROL_PLANE_INTERNAL_SERVICE_SECRET "$a"
set_var CONTROL_PLANE_SERVICE_TOKEN "$a"

b=$(openssl rand -hex 32)
set_var INTERNAL_SERVICE_SECRET "$b"
set_var PROCESSING_INTERNAL_SERVICE_SECRET "$b"

set_var CONTROL_PLANE_OTP_HMAC_SECRET "$(openssl rand -hex 32)"
set_var ALERTING_WEBHOOK_ENCRYPTION_KEY "$(openssl rand -base64 32 | tr '+/' '-_')"

touch "$marker"
echo "Secrets set."
