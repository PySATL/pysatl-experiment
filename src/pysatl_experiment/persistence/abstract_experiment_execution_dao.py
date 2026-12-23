"""Persistence contract for execution history independent of experiment kinds."""

from abc import abstractmethod
from collections.abc import Sequence
from uuid import UUID

from pysatl_experiment.persistence.abstract_experiment_execution_reader import AbstractExperimentExecutionReader
from pysatl_experiment.persistence.models.experiment_execution import ExperimentExecution
from pysatl_experiment.types.step_status import StepStatus


class AbstractExperimentExecutionDAO(AbstractExperimentExecutionReader):
    """Commit history separately from the transactions of individual steps."""

    @abstractmethod
    def start(self, execution: ExperimentExecution, *, scope_id: UUID | None = None) -> None:
        """Durably insert a running attempt before acquiring experiment components."""

    @abstractmethod
    def finish(self, execution: ExperimentExecution) -> None:
        """Complete an existing running attempt without changing its original inputs."""

    def record_pending(self, execution: ExperimentExecution, items: Sequence[tuple[int, str]]) -> None:
        """Register a bounded page of planned assignments before execution."""
        for position, step_id in items:
            self.record_step(execution, position, step_id, StepStatus.PENDING, 0, 0)

    def record_step(
        self, execution: ExperimentExecution, position: int, step_id: str, status: StepStatus, total: int, failed: int
    ) -> None:
        """Record one lifecycle transition when step history is supported."""
