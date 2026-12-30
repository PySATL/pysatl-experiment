"""Source selection for one efficiency estimate."""

from dataclasses import dataclass
from decimal import Decimal

from pysatl_experiment.persistence.models.power_execution_result import PowerExecutionResult
from pysatl_experiment.types.power.power_series import PowerSeries


@dataclass(frozen=True)
class EfficiencyCurve:
    """Identify a curve using a source execution, criterion revision, and level."""

    result_id: str
    source_execution_id: int
    alpha: Decimal
    bindings: tuple[PowerExecutionResult, ...]

    @property
    def series(self) -> tuple[PowerSeries, ...]:
        """Expose the original resolved metadata to report templates."""
        return tuple(binding.series for binding in self.bindings)
