"""Replaceable resolution and construction of sample generators."""

from abc import ABC, abstractmethod

from pysatl_experiment.service.abstract_sample_generator import AbstractSampleGenerator
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec


class AbstractSampleGeneratorFactory(ABC):
    """Resolve library defaults separately from pure configuration parsing."""

    @abstractmethod
    def resolve(self, distribution: DistributionConfig) -> ResolvedGeneratorSpec:
        """Select an implementation and resolve defaults without drawing samples."""

    @abstractmethod
    def create(self, spec: ResolvedGeneratorSpec) -> AbstractSampleGenerator:
        """Create the exact resolved implementation or reject an incompatible spec."""
