"""Time complexity identities sharing resolved generation with execution."""

from __future__ import annotations

from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.service.planning.configuration_time_complexity_identity_service import (
    ConfigurationTimeComplexityIdentityService,
)
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


class ResolvedTimeComplexityIdentityService(ConfigurationTimeComplexityIdentityService):
    """Resolve generator and criterion defaults while preserving measurement identity rules."""

    @override
    def __init__(
        self,
        generator_factory: AbstractSampleGeneratorFactory,
        *,
        criterion_factory: AbstractCriterionFactory,
        measurement_environment: str,
    ) -> None:
        super().__init__(
            generator_revision="resolved-by-generator-factory",
            criterion_revision="resolved-by-criterion-factory",
            measurement_environment=measurement_environment,
        )
        self._generator_factory = generator_factory
        self._criterion_factory = criterion_factory

    @override
    def create_series_id(self, distribution: DistributionConfig, seed: int) -> str:
        """Use the exact same resolved-series identity as indexed generation."""
        return IndexedSampleGenerator.series_id_for(
            self._generator_factory.resolve(distribution), seed, purpose=IndexedSampleGenerator.MEASUREMENT
        )

    @override
    def create_criterion_id(self, hypothesis: str, criterion: CriterionConfig) -> str:
        """Identify the resolved implementation and its effective constructor defaults."""
        return self._criterion_factory.resolve(hypothesis, criterion).criterion_id
