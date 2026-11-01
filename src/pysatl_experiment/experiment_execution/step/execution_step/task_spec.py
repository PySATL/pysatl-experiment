"""Shared task specification for experiment execution steps."""

from dataclasses import dataclass, field
from typing import Any

from pysatl_experiment.types import ExperimentType


@dataclass(kw_only=True)
class ExecutionTaskSpec:
    """
    Base pickle-serializable task specification for execution steps.

    Contains only primitive serializable types shared by all execution experiments.
    """

    experiment_type: ExperimentType
    """Experiment type."""
    statistic_class_name: str
    """Statistic class name."""
    statistic_module: str
    """Module containing statistic implementation."""
    sample_size: int
    """Generated sample size."""
    monte_carlo_count: int
    """Monte Carlo iterations count."""
    db_path: str
    """Database connection path."""
    experiment_name: str = ""
    """Experiment name used to scope generated samples."""
    criterion_code: str = ""
    """Criterion code used by result storage."""
    criterion_parameters: dict[str, float] | list[float] = field(default_factory=dict)
    """Criterion parameters used by result storage."""
    sample_generator_code: str = ""
    """Generator code used to load random samples."""
    sample_generator_parameters: dict[str, Any] | list[float] = field(default_factory=dict)
    """Generator parameters used to load random samples."""
