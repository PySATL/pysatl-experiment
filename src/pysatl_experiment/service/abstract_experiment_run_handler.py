"""Register a lifecycle implementation for an experiment kind."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.configuration.loaded_config import LoadedConfig
from pysatl_experiment.types.execution.experiment_run_result import ExperimentRunResult


class AbstractExperimentRunHandler(ABC):
    """Handle one experiment family without changing generic dispatch."""

    @abstractmethod
    def run(self, loaded: LoadedConfig) -> ExperimentRunResult:
        """Validate source data, acquire resources, and execute a planned run."""
