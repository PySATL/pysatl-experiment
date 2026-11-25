"""Computation work over immutable experiment-local series."""

from dataclasses import dataclass
from decimal import Decimal

from pysatl_experiment.types.critical_value.critical_value_series import CriticalValueSeries
from pysatl_experiment.configuration.models.task_failure_policy import TaskFailurePolicy
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class CriticalValueTask(ExperimentTask):
    """Describe statistic gaps and library critical-value calculations."""

    series: tuple[CriticalValueSeries, ...]
    significance_levels: tuple[Decimal, ...]
    read_batch_size: int
    catalog_max_statistics: int
    write_batch_size: int = 100
    parallel_workers: int = 1
    failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST
    failure_threshold: float = 0.01
