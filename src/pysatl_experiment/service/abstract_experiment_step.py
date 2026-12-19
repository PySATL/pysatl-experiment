"""Contract for executing prepared assignments."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.planning.experiment_task import ExperimentTask


class AbstractExperimentStep(ABC):
    """Execute task data using dependencies supplied during assembly."""

    @abstractmethod
    def execute(self, task: ExperimentTask) -> None:
        """Perform assigned work without planning or invoking other steps."""
