"""Read-only contract for existing execution history."""

from abc import ABC, abstractmethod

from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.experiment_execution import ExperimentExecution


class AbstractExperimentExecutionReader(ABC):
    """Expose history queries without mutation methods."""

    @abstractmethod
    def read(self, execution_id: int) -> ExperimentExecution | None:
        """Read one attempt by its public identifier."""

    @abstractmethod
    def latest(self, experiment_name: str, *, successful_only: bool = False) -> ExperimentExecution | None:
        """Read the most recently started attempt, optionally restricted to successes."""

    @abstractmethod
    def read_batch(
        self, experiment_name: str, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[ExperimentExecution]:
        """Read history in execution identifier order using bounded pages."""
