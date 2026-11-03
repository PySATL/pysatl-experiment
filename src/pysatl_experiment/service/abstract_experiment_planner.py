"""Contract for planning without modifying persisted data."""

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan


ConfigT = TypeVar("ConfigT", bound=AbstractExperimentConfig, contravariant=True)


class AbstractExperimentPlanner(Generic[ConfigT], ABC):
    """Determine assignments and order using configuration and injected DAOs."""

    @abstractmethod
    def plan(self, config: ConfigT) -> ExperimentPlan:
        """Read saved state and plan work, accounting for any planned deletion."""
