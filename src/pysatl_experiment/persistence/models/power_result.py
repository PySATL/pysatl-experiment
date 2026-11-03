"""Compact rejection counts for an exact statistic range and frozen calibration."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

from pysatl_experiment.persistence.models.power_calibration import PowerCalibration


if TYPE_CHECKING:
    from pysatl_experiment.types.power.power_series import PowerSeries


@dataclass(frozen=True)
class PowerResult:
    """Checkpoint an aggregate without retaining a list of per-sample decisions."""

    experiment_name: str
    result_id: str
    samples_count: int
    rejected_count: int

    def __post_init__(self) -> None:
        """Reject invalid binomial counts."""
        if not self.experiment_name or not self.result_id or self.samples_count <= 0:
            raise ValueError("Power results need identities and positive counts")
        if not 0 <= self.rejected_count <= self.samples_count:
            raise ValueError("Rejected count must lie within the processed sample count")

    @staticmethod
    def key_for(series: PowerSeries, calibration: PowerCalibration) -> str:
        """Separate changes in source ranges, criterion implementations, and bounds."""
        payload = {"series": asdict(series), "calibration": asdict(calibration)}
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
