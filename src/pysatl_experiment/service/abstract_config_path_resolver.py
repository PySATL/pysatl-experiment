"""Resolve paths in the independently defined configuration of an experiment kind."""

from abc import ABC, abstractmethod
from pathlib import Path

from pysatl_experiment.types.configuration.raw_config import RawConfig


class AbstractConfigPathResolver(ABC):
    """Normalize references before a source-independent parser validates them."""

    @abstractmethod
    def resolve(self, raw: RawConfig, source_path: Path) -> RawConfig:
        """Return normalized values without creating persistent state."""
