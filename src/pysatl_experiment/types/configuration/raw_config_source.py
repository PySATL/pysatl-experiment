"""In-memory configuration source with an explicit path base."""

from dataclasses import dataclass
from pathlib import Path

from pysatl_experiment.types.configuration.raw_config import RawConfig


@dataclass(frozen=True)
class RawConfigSource:
    """Pair raw configuration with its base directory for relative paths."""

    raw: RawConfig
    base_directory: Path
