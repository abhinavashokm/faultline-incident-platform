"""Constants for the API Gateway service."""

REQUEST_ID_HEADER = "X-Request-ID"

STANDARD_HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]

CORS_ALLOW_HEADERS = [
    "Authorization",
    "Content-Type",
    REQUEST_ID_HEADER,
    "X-Faultline-Key",
    "X-Project-Key",
]
CORS_EXPOSE_HEADERS = [REQUEST_ID_HEADER]

DEFAULT_CLIENT_IP = "127.0.0.1"
RATE_LIMIT_REDIS_KEY_PREFIX = "gateway:ratelimit:"
HEALTH_PATH_PREFIX = "/health"
DEFAULT_RETRY_AFTER_SECONDS = 60

PRINCIPAL_HEADER_PREFIX = "x-principal"
STRIPPED_PROXY_HEADERS = frozenset(
    {
        "host",
        "x-request-id",
        "x-forwarded-for",
        "x-forwarded-proto",
    }
)
