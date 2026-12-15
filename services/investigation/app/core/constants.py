"""Constants for the Investigation service."""

INVESTIGATION_SCHEMA = "investigation"

SUBJECT_TYPES = ("incident", "issue")
INVESTIGATION_STATUSES = ("pending", "running", "completed", "inconclusive", "failed")
ACTIVE_INVESTIGATION_STATUSES = ("pending", "running")
CONFIDENCE_LABELS = ("low", "medium", "high")

MAX_SUBJECT_TYPE_LENGTH = 20
MAX_CONFIDENCE_LABEL_LENGTH = 30
MAX_MODEL_NAME_LENGTH = 100
