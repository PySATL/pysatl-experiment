"""Register validated configuration files without starting experiments."""

from pathlib import Path

from pysatl_experiment.persistence.abstract_experiment_registry_dao import AbstractExperimentRegistryDAO
from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.experiment_command_registry import ExperimentCommandRegistry


class ExperimentRegistrationService:
    """Coordinate configuration validation and persistent registration."""

    def __init__(
        self,
        registry: AbstractExperimentRegistryDAO,
        commands: ExperimentCommandRegistry,
        *,
        loader: ConfigLoader | None = None,
    ) -> None:
        self._registry = registry
        self._commands = commands
        self._loader = loader if loader is not None else ConfigLoader()

    def register(self, source: Path) -> ExperimentRegistration:
        """Validate a configuration and register its identity and location."""
        loaded = self._loader.load(source)
        registration = self._commands.select(loaded).registration(loaded)
        return self._registry.register(registration)
