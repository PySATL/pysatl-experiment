"""Persistence contract for execution history independent of experiment kinds."""

from abc import abstractmethod

from pysatl_experiment.persistence.abstract_experiment_execution_reader import AbstractExperimentExecutionReader
from pysatl_experiment.persistence.models.experiment_execution import ExperimentExecution
from pysatl_experiment.types.step_status import StepStatus


class AbstractExperimentExecutionDAO(AbstractExperimentExecutionReader):
    """Commit history separately from the transactions of individual steps."""

    @abstractmethod
    def start(self, execution: ExperimentExecution) -> None:
        """Durably insert a running attempt before acquiring experiment components."""

    @abstractmethod
    def finish(self, execution: ExperimentExecution) -> None:
        """Complete an existing running attempt without changing its original inputs."""

    def record_step(
        self, execution: ExperimentExecution, position: int, step_id: str, status: StepStatus, total: int, failed: int
    ) -> None:
        """Record one lifecycle transition when step history is supported."""
