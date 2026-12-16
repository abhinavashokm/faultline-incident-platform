class InvestigationError(Exception):
    """Base domain exception for the Investigation service."""


class NotFoundError(InvestigationError):
    """Raised when a requested resource does not exist or is outside workspace scope."""


class ConflictError(InvestigationError):
    """Raised when an operation conflicts with the current resource state."""


class ServiceUnavailableError(InvestigationError):
    """Raised when a required downstream dependency is unavailable."""


class EmbeddingError(InvestigationError):
    """Raised when generating embeddings fails or returns invalid dimensions."""

    def __init__(self, message: str = "", *, fatal: bool = False) -> None:
        super().__init__(message)
        self.fatal = fatal
