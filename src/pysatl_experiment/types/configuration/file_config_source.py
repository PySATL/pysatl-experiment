"""File-based configuration source."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FileConfigSource:
    """Identify a configuration file to load for an experiment run."""

    path: Path
