"""Report projection of a versioned library critical-value calculation."""

from dataclasses import dataclass
from decimal import Decimal
from math import isfinite

from pysatl_experiment.types.critical_value.critical_value_series import CriticalValueSeries


@dataclass(frozen=True)
class CriticalValueEstimate:
    """Attach archived bounds and their actual source to requested experiment work."""

    series: CriticalValueSeries
    samples_count: int
    significance_level: Decimal
    lower: float | None
    upper: float | None
    source_id: str
    calculation_id: str
    method: str = "linear-v1"

    def __post_init__(self) -> None:
        """Validate finite bounds and retain the exact source count and tail policy."""
        if isinstance(self.samples_count, bool) or self.samples_count <= 0:
            raise ValueError("Critical-value estimate requires a positive sample count")
        if not self.significance_level.is_finite() or not 0 < self.significance_level < 1:
            raise ValueError("Critical-value estimate requires alpha in (0, 1)")
        direction = self.series.calibration.alternative
        expected = {"left": (True, False), "right": (False, True), "two_tailed": (True, True)}[direction]
        if (self.lower is not None, self.upper is not None) != expected:
            raise ValueError("Critical bounds must match the declared alternative")
        if any(value is not None and not isfinite(value) for value in (self.lower, self.upper)):
            raise ValueError("Critical bounds must be finite")
        if self.lower is not None and self.upper is not None and self.lower > self.upper:
            raise ValueError("Lower critical bound exceeds the upper bound")
