"""Task failure policy definitions."""

from enum import Enum


class TaskFailurePolicy(Enum):
    """Policies for handling individual task failures during parallel execution."""

    FAIL_FAST = "fail_fast"
    ISOLATE = "isolate"

    @classmethod
    def list(cls) -> list[str]:
        """Return all enum values."""
        return [member.value for member in cls]
