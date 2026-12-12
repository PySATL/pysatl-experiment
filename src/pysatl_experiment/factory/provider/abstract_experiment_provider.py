"""Single registration contract for all operations of an experiment kind."""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from pysatl_experiment.persistence.abstract_experiment_deletion_dao import AbstractExperimentDeletionDAO
from pysatl_experiment.persistence.abstract_experiment_registry_dao import AbstractExperimentRegistryDAO
from pysatl_experiment.service.abstract_experiment_command_handler import AbstractExperimentCommandHandler
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver


if TYPE_CHECKING:
    from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow


class AbstractExperimentProvider(ABC):
    """Supply commands and permanent cleanup together, without storage assumptions."""

    @property
    @abstractmethod
    def kind(self) -> str:
        """Return the registered experiment kind."""

    @abstractmethod
    def create_command_handler(
        self,
        registry: AbstractExperimentRegistryDAO,
        *,
        environment_id: str | None = None,
        progress: AbstractProgressObserver | None = None,
    ) -> AbstractExperimentCommandHandler:
        """Bind configuration, planning, and execution operations."""

    @abstractmethod
    def create_deletion_handler(self) -> AbstractExperimentDeletionDAO:
        """Supply complete owned-data cleanup independently of computation resources."""

    def create_configuration_flow(self) -> "AbstractConfigurationFlow | None":
        """Optionally supply a terminal-independent configuration dialog."""
        return None
