"""Plan standalone labelled sample generation."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from contextlib import nullcontext
from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.persistence.abstract_labelled_sample_dao import AbstractLabelledSampleDAO
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.service.planning.experiment_plan_builder import ExperimentPlanBuilder
from pysatl_experiment.service.planning.missing_range_planner import MissingRangePlanner
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.configuration.generation_only_experiment_config import GenerationOnlyExperimentConfig
from pysatl_experiment.types.configuration.uniform_parameter_config import UniformParameterConfig
from pysatl_experiment.types.planning.experiment_plan import AtomicScope, ExperimentPlan
from pysatl_experiment.types.planning.experiment_plan_item import ExperimentPlanItem
from pysatl_experiment.types.planning.generation_only_deletion_task import GenerationOnlyDeletionTask
from pysatl_experiment.types.planning.labelled_generation_task import LabelledGenerationTask


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


class GenerationOnlyExperimentPlanner(AbstractExperimentPlanner[GenerationOnlyExperimentConfig]):
    """Identify series by effective arguments, parameter rules and RNG revision."""

    def __init__(
        self,
        samples: AbstractLabelledSampleDAO,
        generators: AbstractSampleGeneratorFactory,
        *,
        atomic: AtomicScope = nullcontext,
    ) -> None:
        self._atomic = atomic
        self._samples = samples
        self._generators = generators

    @override
    def plan(self, config: GenerationOnlyExperimentConfig) -> ExperimentPlan:
        """Resolve parameter bounds before scheduling cleanup or missing intervals."""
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
        series = f"{revision}:{digest}"
        empty = config.run_mode == "overwrite"
        with ExperimentPlanBuilder(atomic=self._atomic) as work:
            if empty:
                work.append(ExperimentPlanItem("delete", GenerationOnlyDeletionTask(config.experiment_name)))

            def generation_items() -> Iterator[ExperimentPlanItem]:
                for size in settings.sample_sizes:
                    query = GeneratedSampleQuery(
                        experiment_name=config.experiment_name,
                        series_id=series,
                        sample_size=size,
                        sample_index_start=0,
                        sample_index_stop=settings.samples_count,
                    )
                    for gap in MissingRangePlanner.plan(
                        query, settings.write_batch_size, self._samples.read_indices, empty
                    ):
                        yield ExperimentPlanItem(
                            "generate",
                            LabelledGenerationTask(
                                gap,
                                spec,
                                settings.seed,
                                settings.write_batch_size,
                                settings.parallel_workers,
                                failure_policy=settings.failure_policy,
                                failure_threshold=settings.failure_threshold,
                                intervals=intervals,
                            ),
                        )

            work.extend(generation_items())
            if empty:
                work.seal_atomic_prefix()
            return work.build()
