"""Statistical result of fitting an efficiency measure."""

from dataclasses import dataclass

from pysatl_experiment.types.efficiency.power_point import PowerPoint


@dataclass(frozen=True)
class EfficiencyEstimate:
    """Record the slope, its uncertainty, the exact points used, and the reference value.

    ``analytic`` is the asymptotic exponent from a closed-form formula when a
    provider supports the configured distributions; it stays ``None`` when no
    analytic comparison is available. It is a large-sample limit and is not
    expected to equal the finite-sample ``rho``.
    """

    rho: float
    standard_error: float
    confidence_interval: tuple[float, float]
    points: tuple[PowerPoint, ...]
    analytic: float | None = None
