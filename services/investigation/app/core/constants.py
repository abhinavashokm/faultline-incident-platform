"""Constants for the Investigation service."""

INVESTIGATION_SCHEMA = "investigation"

SUBJECT_TYPES = ("incident", "issue")
INVESTIGATION_STATUSES = ("pending", "running", "completed", "inconclusive", "failed")
ACTIVE_INVESTIGATION_STATUSES = ("pending", "running")
CONFIDENCE_LABELS = ("low", "medium", "high")

EVIDENCE_SOURCE_TYPES = (
    "issue",
    "alert",
    "deployment",
    "release",
    "incident",
    "knowledge_chunk",
    "loki",
    "prometheus",
    "github",
)
EVIDENCE_COLLECTION_STATUSES = ("collected", "unavailable", "empty")

RECOMMENDATION_ACTION_TYPES = (
    "rollback",
    "config_change",
    "code_fix",
    "investigate_further",
    "other",
)
# Extended when approval workflows are added
RECOMMENDATION_STATUSES = ("proposed",)
RECOMMENDATION_PRIORITIES = ("low", "medium", "high")

KNOWLEDGE_SOURCE_TYPES = ("runbook", "resolved_incident", "past_investigation", "manual")
KNOWLEDGE_DOCUMENT_STATUSES = ("pending", "ready", "failed")

MAX_SUBJECT_TYPE_LENGTH = 20
MAX_CONFIDENCE_LABEL_LENGTH = 30
MAX_MODEL_NAME_LENGTH = 100
MAX_SOURCE_TYPE_LENGTH = 50
MAX_COLLECTION_STATUS_LENGTH = 20
MAX_ACTION_TYPE_LENGTH = 30
MAX_PRIORITY_LENGTH = 30
MAX_DOCUMENT_TITLE_LENGTH = 255
MAX_CONTENT_HASH_LENGTH = 128
MAX_DOCUMENT_STATUS_LENGTH = 20
MAX_EMBEDDING_MODEL_LENGTH = 100
EMBEDDING_DIMENSIONS = 1536

DEFAULT_EMBEDDING_PROVIDER = "openai"
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_CHUNK_SIZE_TOKENS = 300
DEFAULT_CHUNK_OVERLAP_TOKENS = 50
DEFAULT_EMBEDDING_TIMEOUT_SECONDS = 30.0
DEFAULT_EMBEDDING_BATCH_SIZE = 64
TOKENS_PER_WORD_ESTIMATE = 1.33

DEFAULT_RETRIEVAL_TOP_K_RUNBOOKS = 3
DEFAULT_RETRIEVAL_TOP_K_INCIDENTS = 2
DEFAULT_RETRIEVAL_MIN_SCORE = 0.5
DEFAULT_RETRIEVAL_QUERY_MAX_CHARS = 2000
KNOWLEDGE_DOCUMENT_STATUS_READY = "ready"
RETRIEVAL_SOURCE_RUNBOOK = "runbook"
RETRIEVAL_SOURCE_RESOLVED_INCIDENT = "resolved_incident"
