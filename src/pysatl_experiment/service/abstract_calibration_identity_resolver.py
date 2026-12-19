"""Resolve criterion metadata and validate compatibility with the null generator."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.critical_value.calibration_identity import CalibrationIdentity
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec


class AbstractCalibrationIdentityResolver(ABC):
    """Keep library hypothesis and calibration checks outside generic planning."""

    @abstractmethod
    def resolve(
        self, criterion: ResolvedCriterionSpec, generator: ResolvedGeneratorSpec, sample_size: int
    ) -> CalibrationIdentity:
        """Resolve a supported tail and reject generation outside the fixed null parameters."""
