"""Extensible configuration, planning, and execution operations for one kind."""

from abc import abstractmethod

from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration
from pysatl_experiment.service.abstract_experiment_run_handler import AbstractExperimentRunHandler
from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.loaded_config import LoadedConfig
from pysatl_experiment.types.configuration.raw_config import RawConfig
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan


class AbstractExperimentCommandHandler(AbstractExperimentRunHandler):
    """Register a kind once for every user-facing operation."""

    @abstractmethod
    def validate(self, loaded: LoadedConfig) -> AbstractExperimentConfig:
        """Validate without acquiring runtime resources."""

    @abstractmethod
    def plan(self, loaded: LoadedConfig) -> ExperimentPlan:
        """Inspect checkpoints without mutating persistent state."""

    @abstractmethod
    def registration(self, loaded: LoadedConfig) -> ExperimentRegistration:
        """Describe a validated experiment's location."""

    @abstractmethod
    def draft(self, name: str) -> RawConfig:
        """Return editable starter settings for this kind."""
