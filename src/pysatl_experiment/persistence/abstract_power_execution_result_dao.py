"""Persistence contract for the exact inputs of secondary power analyses."""

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from decimal import Decimal

from pysatl_experiment.persistence.models.power_execution_result import PowerExecutionResult


class AbstractPowerExecutionResultDAO(ABC):
    """Store execution references independently of reusable aggregates."""

    @abstractmethod
    def write(self, bindings: Iterable[PowerExecutionResult], *, batch_size: int) -> None:
        """Commit the entire stream of bindings or roll back on failure."""

    @abstractmethod
    def iterate(
        self, experiment_name: str, execution_id: int, scenario_name: str, alpha: Decimal
    ) -> Iterator[PowerExecutionResult]:
        """Read one scenario and level in original declaration order."""
