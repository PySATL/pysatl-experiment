"""Errors produced by configuration validation."""

from collections.abc import Sequence
from pathlib import Path

from pysatl_experiment.types.configuration.config_issue import ConfigIssue


class ConfigValidationError(ValueError):
    """Collect invalid fields without including secrets from the source values."""

    def __init__(self, issues: Sequence[ConfigIssue], *, source_path: Path | None = None) -> None:
        self.issues = tuple(issues)
        self.source_path = source_path
        prefix = f"{source_path}: " if source_path is not None else ""
        super().__init__(prefix + "\n".join(map(str, issues)))
