"""Constants for the Alerting service."""

DEFAULT_DELIVERY_BATCH_SIZE = 50
WEBHOOK_SIGNING_SECRET_PREFIX = "whsec_"
WEBHOOK_SIGNING_SECRET_BYTES = 32
DEFAULT_HTTPS_PORT = 443

DEFAULT_PAGE_LIMIT = 25
MIN_PAGE_LIMIT = 1
MAX_PAGE_LIMIT = 100

MAX_RULE_NAME_LENGTH = 150
MAX_RULE_TYPE_LENGTH = 50
MAX_SEVERITY_LENGTH = 30
MAX_ENVIRONMENT_LENGTH = 100
MAX_CHANNEL_NAME_LENGTH = 150

RESERVED_WEBHOOK_HEADER_PREFIX = "x-faultline-"
RESERVED_WEBHOOK_HEADERS = frozenset(
    {
        "host",
        "content-length",
        "content-type",
        "authorization",
        "connection",
        "transfer-encoding",
    }
)
