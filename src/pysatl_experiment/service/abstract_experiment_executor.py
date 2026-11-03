"""Execute a prepared plan without experiment-specific ordering rules."""

from abc import ABC, abstractmethod
from collections.abc import Mapping

from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan


class AbstractExperimentExecutor(ABC):
    """Bind plan items to registered step implementations."""

    @abstractmethod
    def execute(self, plan: ExperimentPlan, steps: Mapping[str, AbstractExperimentStep]) -> None:
        """Execute the plan in order, stopping on the first failure."""
