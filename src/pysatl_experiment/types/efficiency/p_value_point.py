"""A compact, independently reusable Monte Carlo result."""

from dataclasses import dataclass
from math import isfinite

from pysatl_experiment.types.critical_value.alternative_direction import AlternativeDirection


@dataclass(frozen=True)
class PValuePoint:
    """Preserve the integer count for the likelihood, including zero."""

    sample_size: int
    samples_count: int
    threshold: float
    exceedance_count: int
    tail: AlternativeDirection

    def __post_init__(self) -> None:
        """Reject invalid or inconsistent observations."""
        if self.sample_size <= 0 or self.samples_count <= 0 or not isfinite(self.threshold):
            raise ValueError("Invalid sample size, trial count or threshold")
        if self.tail not in ("left", "right", "two_tailed") or not 0 <= self.exceedance_count <= self.samples_count:
            raise ValueError("Invalid tail or exceedance count")
        if self.p_value > 1:
            raise ValueError("Invalid two-sided count")

    @property
    def p_value(self) -> float:
        """Return the raw empirical probability for the declared tail."""
        return (2 if self.tail == "two_tailed" else 1) * self.exceedance_count / self.samples_count
