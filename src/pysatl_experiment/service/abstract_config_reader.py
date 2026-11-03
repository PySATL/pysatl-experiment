"""Contract for configuration format readers."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.configuration.raw_config import RawConfig


class AbstractConfigReader(ABC):
    """Decode source text without validating experiment-specific fields."""

    @abstractmethod
    def read(self, content: str) -> RawConfig:
        """Return raw values or raise ConfigReadError for invalid source text."""
