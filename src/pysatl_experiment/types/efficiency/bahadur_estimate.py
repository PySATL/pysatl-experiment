"""Final Bahadur result, including the observations needed for reporting."""

from dataclasses import dataclass

from pysatl_experiment.types.efficiency.p_value_point import PValuePoint


@dataclass(frozen=True)
class BahadurEstimate:
    """Record the selected model and conditional uncertainty, if identifiable."""

    rho: float
    standard_error: float | None
    confidence_interval: tuple[float, float] | None
    model: str
    points: tuple[PValuePoint, ...]
