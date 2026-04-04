from enum import Enum

__all__ = [
    "AgoraError",
    "BudgetExhaustedError",
    "ConfigError",
    "DaemonError",
    "ErrorClassification",
    "LockTimeoutError",
    "PermanentError",
    "ReChunkRequired",
    "TransientError",
]


class ErrorClassification(Enum):
    TRANSIENT = "transient"
    PERMANENT = "permanent"
    BUDGET = "budget"


class AgoraError(Exception):
    """Base exception for all Agora errors."""


class TransientError(AgoraError):
    """Retriable error (network, rate limit, server unavailable)."""


class PermanentError(AgoraError):
    """Non-retriable error (auth, bad request, corrupt file)."""


class BudgetExhaustedError(AgoraError):
    """Token or cost budget exceeded. Daemon pauses, does not fail."""


class ConfigError(AgoraError):
    """Invalid or missing configuration."""


class DaemonError(AgoraError):
    """Daemon lifecycle error (already running, not running, failed to start)."""


class LockTimeoutError(AgoraError):
    """Lock acquisition timed out."""


class ReChunkRequired(AgoraError):
    """Raised when content exceeds context window and needs re-chunking."""

    def __init__(self, current_chunk_size: int) -> None:
        self.current_chunk_size = current_chunk_size
        super().__init__(f"Re-chunk required (current size: {current_chunk_size})")
