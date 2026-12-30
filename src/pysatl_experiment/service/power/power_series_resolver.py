"""Resolve exact identities shared by power producers and consumers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_calibration_identity_resolver import AbstractCalibrationIdentityResolver
from pysatl_experiment.service.criterion.criterion_set_resolver import CriterionSetResolver
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.types.configuration.power_experiment_config import PowerExperimentConfig
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.power.power_series import PowerSeries


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


class PowerSeriesResolver:
    """Resolve the source range and calibration identity for each configured size."""

    def __init__(
        self,
        generators: AbstractSampleGeneratorFactory,
        criteria: AbstractCriterionFactory,
        calibrations: AbstractCalibrationIdentityResolver,
    ) -> None:
        self._generators = generators
        self._criteria = CriterionSetResolver(criteria)
        self._calibrations = calibrations

    def generators(self, config: PowerExperimentConfig) -> dict[str, ResolvedGeneratorSpec]:
        """Resolve alternative generators by scenario name."""
        return {scenario.name: self._generators.resolve(scenario.distribution) for scenario in config.scenarios}

    def resolve(
        self, config: PowerExperimentConfig, generators: dict[str, ResolvedGeneratorSpec]
    ) -> tuple[PowerSeries, ...]:
        """Build identities for the configured scenario, criterion, and size combinations."""
        series: list[PowerSeries] = []
        for scenario in config.scenarios:
            null = self._generators.resolve(scenario.hypothesis)
            generator = generators[scenario.name]
            series_id = IndexedSampleGenerator.series_id_for(
                generator, config.generate.seed, purpose=IndexedSampleGenerator.EVALUATION
            )
            resolved = self._criteria.resolve(
                scenario.hypothesis.distribution_type, scenario.criteria, scenario_name=scenario.name
            )
            for spec in resolved:
                for size in config.generate.sample_sizes:
                    samples = GeneratedSampleQuery(
                        experiment_name=config.experiment_name,
                        series_id=series_id,
                        sample_size=size,
                        sample_index_start=0,
                        sample_index_stop=config.generate.samples_count,
                    )
                    series.append(
                        PowerSeries(
                            scenario.name,
                            samples,
                            spec,
                            self._calibrations.resolve(spec, null, size),
                            null,
                            generator,
                        )
                    )
        return tuple(series)
