"""Explicit assignments for power experiment steps."""

from dataclasses import dataclass
from decimal import Decimal

from pysatl_experiment.configuration.models.task_failure_policy import TaskFailurePolicy
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.power.power_series import PowerSeries


@dataclass(frozen=True)
class PowerTask(ExperimentTask):
    """Describe bounded work without embedding datasets or services."""

    series: tuple[PowerSeries, ...]
    significance_levels: tuple[Decimal, ...]
    calibration_min_samples: int
    catalog_max_statistics: int
    read_batch_size: int = 100
    write_batch_size: int = 100
    parallel_workers: int = 1
    failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST
    failure_threshold: float = 0.01

    def __post_init__(self) -> None:
        """Require one experiment, explicit statistic ranges, and positive execution limits."""
        if not self.series or not self.significance_levels:
            raise ValueError("Power tasks require series and significance levels")
        experiments = {item.samples.experiment_name for item in self.series}
        if len(experiments) != 1:
            raise ValueError("A power task must belong to one experiment")
        for name in (
            "calibration_min_samples",
            "catalog_max_statistics",
            "read_batch_size",
            "write_batch_size",
            "parallel_workers",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if self.catalog_max_statistics < self.calibration_min_samples:
            raise ValueError("Calibration limits are reversed")
        if len(set(self.significance_levels)) != len(self.significance_levels):
            raise ValueError("Significance levels must be unique")
        if any(not level.is_finite() or not 0 < level < 1 for level in self.significance_levels):
            raise ValueError("Invalid significance levels")
