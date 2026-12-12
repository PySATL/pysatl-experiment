"""Statistical result of fitting an efficiency measure."""

from dataclasses import dataclass

from pysatl_experiment.types.efficiency.power_point import PowerPoint


@dataclass(frozen=True)
class EfficiencyEstimate:
    """Record the slope, its uncertainty, and the exact points used."""

    rho: float
    standard_error: float
    confidence_interval: tuple[float, float]
    points: tuple[PowerPoint, ...]
