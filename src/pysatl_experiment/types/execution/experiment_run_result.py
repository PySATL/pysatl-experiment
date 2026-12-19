"""Outcome of a completed experiment run."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class ExperimentRunResult:
    """Describe a run's identifier, final status, and generated report paths."""

    execution_id: int
    status: Literal["succeeded", "failed"]
    report_paths: tuple[Path, ...] = ()
