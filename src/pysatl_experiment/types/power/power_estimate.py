"""Report-ready binomial estimates tied to a frozen calibration."""

from dataclasses import dataclass

from pysatl_experiment.persistence.models.power_calibration import PowerCalibration
from pysatl_experiment.persistence.models.power_result import PowerResult
from pysatl_experiment.types.power.power_series import PowerSeries


@dataclass(frozen=True)
class PowerEstimate:
    """Store a power estimate and a conditional 95 percent Wilson interval."""

    series: PowerSeries
    calibration: PowerCalibration
    result: PowerResult
    power: float
    lower: float
    upper: float
