"""Backend contract for persisted critical-value calculations and historical reads."""

from abc import ABC, abstractmethod
from decimal import Decimal

from pysatl_experiment.types.critical_value.critical_value_estimate import CriticalValueEstimate
from pysatl_experiment.types.critical_value.critical_value_series import CriticalValueSeries
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


class AbstractCriticalValueService(ABC):
    """Delegate statistical calculation and storage to a criterion backend."""

    @abstractmethod
    def calculate(
        self,
        series: CriticalValueSeries,
        levels: tuple[Decimal, ...],
        *,
        read_batch_size: int,
        maximum: int,
        write_batch_size: int = 100,
        parallel_workers: int = 1,
        failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST,
        failure_threshold: float = 0.01,
    ) -> str:
        """Persist bounds and return an immutable backend calculation identifier."""

    @abstractmethod
    def read(self, calculation_id: str, series: CriticalValueSeries, level: Decimal) -> CriticalValueEstimate:
        """Read a saved calculation without recomputing or resolving the live catalog."""
