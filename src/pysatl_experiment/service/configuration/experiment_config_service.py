"""Coordinate configuration loading, path resolution, and typed parsing."""

from pathlib import Path
from typing import Generic, TypeVar

from pysatl_experiment.exception.config_validation_error import ConfigValidationError
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_config_path_resolver import AbstractConfigPathResolver
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.config_path_resolver import ConfigPathResolver
from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.loaded_config import LoadedConfig


ConfigT = TypeVar("ConfigT", bound=AbstractExperimentConfig)


class ExperimentConfigService(Generic[ConfigT]):
    """Use the same source-relative configuration flow for CLI and Docker callers."""

    def __init__(
        self,
        parser: AbstractConfigParser[ConfigT],
        *,
        loader: ConfigLoader | None = None,
        path_resolver: AbstractConfigPathResolver | None = None,
    ) -> None:
        self._parser = parser
        self._loader = loader if loader is not None else ConfigLoader()
        self._paths = path_resolver if path_resolver is not None else ConfigPathResolver()

    def load(self, path: str | Path) -> ConfigT:
        """Read a configuration file, normalize its paths, and validate its data."""
        return self.parse(self._loader.load(path))

    def parse(self, loaded: LoadedConfig) -> ConfigT:
        """Resolve source-relative paths before invoking the source-independent parser."""
        normalized = self._paths.resolve(loaded.raw, loaded.source_path)
        try:
            return self._parser.parse(normalized)
        except ConfigValidationError as error:
            raise ConfigValidationError(error.issues, source_path=loaded.source_path) from error
