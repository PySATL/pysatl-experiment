"""Replaceable identity rules for reusing benchmark data."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.configuration.measurement_config import MeasurementConfig


class AbstractTimeComplexityIdentityService(ABC):
    """Supply stable identities consistently to planning and execution."""

    @abstractmethod
    def create_series_id(self, distribution: DistributionConfig, seed: int) -> str:
        """Identify generation independently of scenario names and requested counts."""

    @abstractmethod
    def create_criterion_id(self, hypothesis: str, criterion: CriterionConfig) -> str:
        """Identify the hypothesis, criterion implementation, and parameters."""

    @abstractmethod
    def create_measurement_id(self, measurement: MeasurementConfig) -> str:
        """Identify the timing protocol and compatible execution environment."""
