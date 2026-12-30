"""Resolve reproducible labelled series independently of experiment planning."""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.service.abstract_labelled_series_resolver import AbstractLabelledSeriesResolver
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.configuration.generation_only_experiment_config import GenerationOnlyExperimentConfig
from pysatl_experiment.types.configuration.uniform_parameter_config import UniformParameterConfig
from pysatl_experiment.types.generation.resolved_labelled_series import ResolvedLabelledSeries


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


class LabelledSeriesResolver(AbstractLabelledSeriesResolver):
    """Identify a series by the resolved generator, seed and ordered parameter rules."""

    def __init__(self, generators: AbstractSampleGeneratorFactory) -> None:
        self._generators = generators

    @override
    def resolve(self, config: GenerationOnlyExperimentConfig) -> ResolvedLabelledSeries:
        """Validate both endpoints and preserve the stored v1 and v2 identifiers."""
        settings = config.generate
        distribution = config.distribution
        args = distribution.distribution_params
        intervals = tuple(
            (name, value.low, value.high)
            for name, value in sorted(args.items())
            if isinstance(value, UniformParameterConfig)
        )
        params = {
            name: value.low if isinstance(value, UniformParameterConfig) else value for name, value in args.items()
        }
        spec = self._generators.resolve(
            DistributionConfig(distribution_type=distribution.distribution_type, distribution_params=params)
        )
        if intervals:
            params.update({name: high for name, _, high in intervals})
            self._generators.resolve(
                DistributionConfig(distribution_type=distribution.distribution_type, distribution_params=params)
            )
        base = IndexedSampleGenerator.series_id_for(spec, settings.seed)
        digest = hashlib.sha256(json.dumps([base, intervals]).encode()).hexdigest()
        revision = "labelled-v2" if intervals else "labelled-v1"
        return ResolvedLabelledSeries(f"{revision}:{digest}", spec, intervals)
