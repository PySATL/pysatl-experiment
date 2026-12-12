"""Contract for estimating efficiency from a power curve."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from pysatl_experiment.types.efficiency.efficiency_estimate import EfficiencyEstimate
from pysatl_experiment.types.efficiency.power_point import PowerPoint


class AbstractEfficiencyEstimator(ABC):
    """Estimate an efficiency coefficient from compact power observations."""

    @abstractmethod
    def estimate(self, points: Sequence[PowerPoint], min_power: float) -> EfficiencyEstimate:
        """Return the estimate and the observations used in the fit."""
