"""Count processor outcomes in the calling execution context."""

import logging
from contextvars import ContextVar
from dataclasses import dataclass

from pysatl_experiment.exception.task_failures_exceeded_error import TaskFailuresExceededError
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


logger = logging.getLogger(__name__)


@dataclass
class TaskOutcomes:
    """Track observed results without retaining inputs or tracebacks."""

    total: int = 0
    failed: int = 0

    def record(self, *, failed: bool = False) -> None:
        """Include a completed call in batch and current step counts."""
        self.total += 1
        self.failed += int(failed)
        step = current_step.get()
        if step is not None:
            step.total += 1
            step.failed += int(failed)

    def handle_failure(self, index: int, policy: TaskFailurePolicy) -> None:
        """Propagate the active processor exception unless isolation is enabled."""
        self.record(failed=True)
        if policy is not TaskFailurePolicy.ISOLATE:
            raise
        logger.exception("Task %s failed; continuing with remaining tasks.", index)

    def check(self, threshold: float) -> None:
        """Check the observed share after consuming even unsized streams."""
        if not self.failed:
            return
        logger.warning("%s of %s tasks failed; results are incomplete", self.failed, self.total)
        if self.failed / self.total > threshold:
            raise TaskFailuresExceededError(
                f"{self.failed} of {self.total} tasks failed ({self.failed / self.total:.2%}), "
                f"which exceeds the configured threshold ({threshold:.2%})."
            )


current_step: ContextVar[TaskOutcomes | None] = ContextVar("current_step", default=None)
