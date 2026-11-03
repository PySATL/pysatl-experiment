"""Register each experiment kind once for commands and permanent deletion."""

from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

from pysatl_experiment.factory.provider.abstract_experiment_provider import AbstractExperimentProvider
from pysatl_experiment.persistence.abstract_experiment_deletion_dao import AbstractExperimentDeletionDAO
from pysatl_experiment.persistence.abstract_experiment_registry_dao import AbstractExperimentRegistryDAO
from pysatl_experiment.service.configuration.experiment_command_registry import ExperimentCommandRegistry
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver


if TYPE_CHECKING:
    from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow


class ExperimentProviderRegistry:
    """Keep the same explicit set of kinds across application capabilities."""

    def __init__(self, providers: Iterable[AbstractExperimentProvider]) -> None:
        self._providers: dict[str, AbstractExperimentProvider] = {}
        for provider in providers:
            if not provider.kind.strip():
                raise ValueError("Experiment kind must be nonempty")
            if provider.kind in self._providers:
                raise ValueError(f"Duplicate experiment provider: {provider.kind!r}")
            self._providers[provider.kind] = provider

    @property
    def kinds(self) -> tuple[str, ...]:
        """Return registered kinds in deterministic order."""
        return tuple(sorted(self._providers))

    def create_commands(
        self,
        registry: AbstractExperimentRegistryDAO,
        *,
        environment_id: str | None = None,
        progress_factory: Callable[[], AbstractProgressObserver] | None = None,
    ) -> ExperimentCommandRegistry:
        """Build command adapters without experiment-specific branches."""
        return ExperimentCommandRegistry(
            {
                kind: (
                    provider.create_command_handler(registry, environment_id=environment_id)
                    if progress_factory is None
                    else provider.create_command_handler(
                        registry, environment_id=environment_id, progress=progress_factory()
                    )
                )
                for kind, provider in self._providers.items()
            }
        )

    def create_deletion_handlers(self) -> dict[str, AbstractExperimentDeletionDAO]:
        """Build cleanup adapters without opening experiment runtimes."""
        return {kind: provider.create_deletion_handler() for kind, provider in self._providers.items()}

    def create_configuration_flows(self) -> dict[str, "AbstractConfigurationFlow | None"]:
        """Collect optional dialogs from the same provider registrations."""
        return {kind: provider.create_configuration_flow() for kind, provider in self._providers.items()}
