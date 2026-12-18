# Incident INC-2026-014: Checkout API 500s After v2.18.0 Release

## Symptoms
- Immediately after deploying `checkout-api:v2.18.0`, HTTP 500 errors spiked from 0.1% to 18% on `POST /api/v1/checkout`.
- Error logs reported `KeyError: 'currency_code'` in the payment payload serializer.
- Alerting fired high-error-rate alerts within 3 minutes of the rollout.

## Root Cause
Release `v2.18.0` assumed all upstream cart records contained a `currency_code` field, but legacy cart records created before the schema update omitted it and relied on a default `"USD"` fallback that was accidentally removed in the refactor.

## Fix
Rolled back `checkout-api` to `v2.17.4` to restore service within 6 minutes, then shipped `v2.18.1` restoring the `payload.get("currency_code", "USD")` fallback and adding a unit test for legacy cart payloads.
