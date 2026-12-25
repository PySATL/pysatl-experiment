"""Statistical result of fitting an efficiency measure."""

from dataclasses import dataclass

from pysatl_experiment.types.efficiency.power_point import PowerPoint


@dataclass(frozen=True)
class EfficiencyEstimate:
    """Record the slope, its uncertainty, the exact points used, and the reference value.

    ``analytic`` holds the theoretical reference for the configured distributions
    or ``None`` when unavailable. The fitted ``rho`` may differ from the reference
    even in the large-sample limit.
    """

    rho: float
    standard_error: float
    confidence_interval: tuple[float, float]
    points: tuple[PowerPoint, ...]
    analytic: float | None = None
