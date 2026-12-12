"""Typed contract for experiment-specific configuration validation."""

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.raw_config import RawConfig


ConfigT = TypeVar("ConfigT", bound=AbstractExperimentConfig, covariant=True)


class AbstractConfigParser(Generic[ConfigT], ABC):
    """Convert raw documents into validated experiment configurations."""

    @abstractmethod
    def parse(self, raw: RawConfig) -> ConfigT:
        """Validate normalized raw values without reading files or resolving paths."""
