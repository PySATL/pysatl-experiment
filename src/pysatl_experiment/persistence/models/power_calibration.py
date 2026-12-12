"""Durable critical bounds used by one power experiment."""

import hashlib
import json
from dataclasses import asdict, dataclass
from decimal import Decimal
from math import isfinite

from pysatl_experiment.types.critical_value.calibration_identity import CalibrationIdentity


@dataclass(frozen=True)
class PowerCalibration:
    """Freeze source count and bounds so reuse never silently adopts a newer catalog."""

    identity: CalibrationIdentity
    significance_level: Decimal
    source_count: int
    lower: float | None
    upper: float | None

    def __post_init__(self) -> None:
        """Require finite bounds with the shape dictated by the critical area."""
        if self.source_count <= 0 or not self.significance_level.is_finite() or not 0 < self.significance_level < 1:
            raise ValueError("Invalid calibration source count or significance level")
        left = self.identity.alternative in ("left", "two_tailed")
        right = self.identity.alternative in ("right", "two_tailed")
        if (self.lower is not None) != left or (self.upper is not None) != right:
            raise ValueError("Calibration bounds do not match its alternative")
        if any(not isfinite(value) for value in (self.lower, self.upper) if value is not None):
            raise ValueError("Calibration bounds must be finite")
        if self.lower is not None and self.upper is not None and self.lower > self.upper:
            raise ValueError("Calibration bounds are reversed")

    @staticmethod
    def key_for(identity: CalibrationIdentity, level: Decimal) -> str:
        """Identify a calibration independently of a mutable catalog source count."""
        payload = {"identity": asdict(identity), "alpha": str(level.normalize())}
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    @property
    def calibration_id(self) -> str:
        """Return the experiment-local immutable calibration key."""
        return self.key_for(self.identity, self.significance_level)
