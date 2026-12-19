"""Experiment pipeline step status definitions."""

from enum import Enum


class StepStatus(Enum):
    """Lifecycle statuses of an experiment step."""

    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"

    @classmethod
    def list(cls) -> list[str]:
        """Return all enum values."""
        return [member.value for member in cls]
