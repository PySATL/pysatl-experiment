"""Explicit registration of independently supplied experiment command handlers."""

from collections.abc import Mapping

from pysatl_experiment.service.abstract_experiment_command_handler import AbstractExperimentCommandHandler
from pysatl_experiment.types.configuration.loaded_config import LoadedConfig


class ExperimentCommandRegistry:
    """Share the same kind selection across validation, planning, and execution."""

    def __init__(self, handlers: Mapping[str, AbstractExperimentCommandHandler]) -> None:
        self._handlers = dict(handlers)

    @property
    def kinds(self) -> tuple[str, ...]:
        """Return registered kinds in deterministic order."""
        return tuple(sorted(self._handlers))

    def get(self, kind: str) -> AbstractExperimentCommandHandler:
        """Return a kind's operations, rejecting unsupported extensions."""
        if kind not in self._handlers:
            raise ValueError(f"Unregistered experiment type: {kind!r}")
        return self._handlers[kind]

    def select(self, loaded: LoadedConfig) -> AbstractExperimentCommandHandler:
        """Select from raw metadata without imposing a shared configuration schema."""
        kind = loaded.raw.get("experiment_type")
        if not isinstance(kind, str):
            raise ValueError(f"Unregistered experiment type: {kind!r}")
        return self.get(kind)
