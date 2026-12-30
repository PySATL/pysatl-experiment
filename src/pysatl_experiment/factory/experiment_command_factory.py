"""Compose registered commands for both the Python API and the CLI."""

import os
from collections.abc import Callable
from pathlib import Path

from pysatl_experiment.factory.provider.default_experiment_providers import default_experiment_providers
from pysatl_experiment.factory.provider.experiment_provider_registry import ExperimentProviderRegistry
from pysatl_experiment.persistence.abstract_experiment_registry_dao import AbstractExperimentRegistryDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_lock import SQLAlchemyExperimentLock
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_registry_dao import SQLAlchemyExperimentRegistryDAO
from pysatl_experiment.service.configuration.experiment_command_registry import ExperimentCommandRegistry
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver


REGISTRY_ENVVAR = "PYSATL_EXPERIMENT_REGISTRY"


def default_registry_path() -> Path:
    """Return the user registry location when no override is supplied."""
    return Path.home() / ".pysatl-experiment" / "registry.sqlite"


class ExperimentCommandFactory:
    """Share a user registry and provider set across execution environments."""

    def __init__(
        self,
        registry_path: str | Path | None = None,
        *,
        providers: ExperimentProviderRegistry | None = None,
        progress_factory: Callable[[], AbstractProgressObserver] | None = None,
    ) -> None:
        if registry_path is None:
            registry_path = os.environ.get(REGISTRY_ENVVAR) or default_registry_path()
        directory = os.environ.get("PYSATL_EXPERIMENT_LOCK_DIRECTORY")
        lock = SQLAlchemyExperimentLock(Path(directory)) if directory is not None else None
        self.registry: AbstractExperimentRegistryDAO = SQLAlchemyExperimentRegistryDAO(Path(registry_path), lock=lock)
        self.providers = providers if providers is not None else default_experiment_providers()
        self._progress_factory = progress_factory

    def create(self, environment_id: str | None = None) -> ExperimentCommandRegistry:
        """Build handlers with the requested environment and optional progress observers."""
        return self.providers.create_commands(
            self.registry, environment_id=environment_id, progress_factory=self._progress_factory
        )
