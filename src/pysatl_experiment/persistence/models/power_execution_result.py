"""An immutable reference to one aggregate selected by a power execution."""

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from pysatl_experiment.types.power.power_series import PowerSeries


@dataclass(frozen=True)
class PowerExecutionResult:
    """Keep the resolved series and exact checkpoint keys without copying counts."""

    execution_id: int
    series: "PowerSeries"
    significance_level: Decimal
    calibration_id: str
    result_id: str
