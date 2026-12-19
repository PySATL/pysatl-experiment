"""Base data type for step assignments."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ExperimentTask:
    """Extend with explicit selectors and parameters, without datasets or services."""
