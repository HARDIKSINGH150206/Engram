"""Exception hierarchy (docs/04 §1 Errors). HTTP and MCP map these to status codes / tool errors."""


class EngramError(Exception):
    """Base class for every error Engram raises on purpose."""


class NamespaceError(EngramError):
    """Missing, malformed or disallowed namespace."""


class ValidationError(EngramError):
    """Input too long, bad id, bad enum value."""


class GuardrailBlocked(EngramError):
    """Only raised in strict mode; the default path returns status="blocked"."""


class LMUnavailable(EngramError):
    """The LLM endpoint (LM Studio or a hosted teacher) failed after retries.

    ``status_code`` is the HTTP status of the last failure (``None`` for connection errors and
    timeouts); ``retryable`` says whether waiting and trying again can help (429, 5xx, timeouts).
    """

    def __init__(
        self, message: str, *, status_code: int | None = None, retryable: bool = False
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class ConfirmationRequired(EngramError):
    """Forget / risky action without a valid confirmation token."""


class NotFound(EngramError):
    """Unknown id in this namespace."""


class BackendUnavailable(EngramError):
    """A required local model (embedder / reranker) could not load and ``strict_backends`` forbids
    the hashing / lexical stand-in. Raised so a benchmark can never run on fallback backends."""
