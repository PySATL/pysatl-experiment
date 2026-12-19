"""Dispatch configuration sources to registered experiment lifecycle handlers."""

from collections.abc import Mapping

from pysatl_experiment.context.experiment_run_context import ExperimentRunContext
from pysatl_experiment.service.abstract_experiment_run_handler import AbstractExperimentRunHandler
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.types.configuration.file_config_source import FileConfigSource
from pysatl_experiment.types.configuration.loaded_config import LoadedConfig
from pysatl_experiment.types.execution.experiment_run_result import ExperimentRunResult


class ExperimentRunService:
    """Select handlers by kind without embedding experiment-specific lifecycle rules."""

    def __init__(
        self, handlers: Mapping[str, AbstractExperimentRunHandler], *, loader: ConfigLoader | None = None
    ) -> None:
        self._handlers = dict(handlers)
        self._loader = loader if loader is not None else ConfigLoader()

    def run(self, context: ExperimentRunContext) -> ExperimentRunResult:
        """Load a file or an in-memory source and run its registered experiment kind."""
        source = context.config_source
        if isinstance(source, FileConfigSource):
            loaded = self._loader.load(source.path)
        else:
            loaded = LoadedConfig(source.raw, source.base_directory.resolve() / "inline-config.yaml")
        kind = loaded.raw.get("experiment_type")
        if not isinstance(kind, str) or kind not in self._handlers:
            raise ValueError(f"Unregistered experiment type: {kind!r}")
        return self._handlers[kind].run(loaded)
