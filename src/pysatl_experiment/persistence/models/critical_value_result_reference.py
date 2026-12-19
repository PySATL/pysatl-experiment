"""Experiment ownership of an immutable library calculation."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from pysatl_experiment.types.critical_value.critical_value_series import CriticalValueSeries


@dataclass(frozen=True)
class CriticalValueResultReference:
    """Associate exact planned work with a saved external calculation identifier."""

    experiment_name: str
    work_id: str
    calculation_id: str

    def __post_init__(self) -> None:
        """Require explicit experiment, work, and calculation identities."""
        if not self.experiment_name or not self.work_id or not self.calculation_id:
            raise ValueError("Critical-value references require nonempty identities")

    @staticmethod
    def key_for(series: CriticalValueSeries, level: Decimal) -> str:
        """Identify requested population, criterion revision, null hypothesis, and alpha."""
        payload = {
            "samples": asdict(series.samples),
            "criterion": asdict(series.criterion_spec),
            "calibration": asdict(series.calibration),
            "alpha": str(level.normalize()),
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
