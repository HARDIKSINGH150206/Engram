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
    """LM Studio unreachable after retries (and the fallback also failed)."""


class ConfirmationRequired(EngramError):
    """Forget / risky action without a valid confirmation token."""


class NotFound(EngramError):
    """Unknown id in this namespace."""
