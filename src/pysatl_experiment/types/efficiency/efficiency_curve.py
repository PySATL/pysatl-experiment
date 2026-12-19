"""Source selection for one efficiency estimate."""

from dataclasses import dataclass
from decimal import Decimal

from pysatl_experiment.types.power.power_series import PowerSeries


@dataclass(frozen=True)
class EfficiencyCurve:
    """Identify a curve using a source execution, criterion revision, and level."""

    result_id: str
    source_execution_id: int
    alpha: Decimal
    series: tuple[PowerSeries, ...]
