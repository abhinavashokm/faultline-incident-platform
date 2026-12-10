"""Constants used across the Faultline SDK."""

EVENTS_ENDPOINT = "/api/v1/ingest/errors"
PERFORMANCE_ENDPOINT = "/api/v1/ingest/performance"
HEARTBEAT_ENDPOINT = "/api/v1/ingest/heartbeat"
SDK_VERSION = "0.1.0"

# Histogram versioning (immutable upper bounds in milliseconds)
HISTOGRAM_V1 = [50, 100, 250, 500, 1000, float("inf")]
CURRENT_HISTOGRAM_VERSION = 1

