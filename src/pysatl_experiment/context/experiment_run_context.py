"""Inputs for running an experiment."""

from dataclasses import dataclass

from pysatl_experiment.types.configuration.file_config_source import FileConfigSource
from pysatl_experiment.types.configuration.raw_config_source import RawConfigSource


@dataclass(frozen=True)
class ExperimentRunContext:
    """Specify the configuration source for a complete experiment run."""

    config_source: FileConfigSource | RawConfigSource
