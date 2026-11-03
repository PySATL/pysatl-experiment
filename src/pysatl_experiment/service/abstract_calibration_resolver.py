"""Resolve reusable critical bounds through replaceable criterion backends."""

from abc import ABC, abstractmethod
from decimal import Decimal

from pysatl_experiment.persistence.models.power_calibration import PowerCalibration
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.critical_value.calibration_identity import CalibrationIdentity


class AbstractCalibrationResolver(ABC):
    """Ensure a null source exists and return persisted critical bounds."""

    @abstractmethod
    def resolve(
        self,
        criterion: ResolvedCriterionSpec,
        identity: CalibrationIdentity,
        level: Decimal,
        *,
        minimum: int,
        maximum: int,
        allow_simulation: bool = True,
    ) -> PowerCalibration:
        """Reuse a source or generate, save, and cache a missing calibration."""
