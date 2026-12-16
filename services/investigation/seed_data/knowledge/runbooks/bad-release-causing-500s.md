# Runbook: Bad Release Causing 500s

## Overview
Use this runbook when HTTP 5xx error rates spike immediately following a deployment or configuration rollout.

## Symptoms
- Sudden jump in `5xx` responses correlated with a new release tag or container image digest.
- Application logs show unhandled exceptions (`KeyError`, `AttributeError`, `ValidationError`, or `UndefinedColumnError`).
- Error tracking shows a new issue group or regression in the latest release.

## Diagnostic Steps
1. Compare the timestamp of the 5xx spike against recent deployment events and release versions.
2. Inspect the top stack traces in the new release to distinguish code bugs from missing environment variables or unapplied migrations.
3. Check readiness/liveness probe failures or CrashLoopBackOff events on newly rolled pods.

## Mitigation
1. **Rollback immediately** to the last known good release if the error rate impacts user traffic.
2. Verify 5xx rates return to baseline after rollback completes.
3. If the failure was caused by a missing env var or feature flag, update configuration and re-verify in staging before rolling forward.
