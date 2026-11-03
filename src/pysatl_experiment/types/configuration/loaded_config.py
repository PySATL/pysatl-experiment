"""Decoded configuration documents paired with their source file paths."""

from dataclasses import dataclass
from pathlib import Path

from pysatl_experiment.types.configuration.raw_config import RawConfig


@dataclass(frozen=True)
class LoadedConfig:
    """Keep raw values and the absolute source file path separate."""

    raw: RawConfig
    source_path: Path

    def __post_init__(self) -> None:
        """Require an absolute source path for deterministic path resolution."""
        if not self.source_path.is_absolute():
            raise ValueError("source_path must be absolute")
