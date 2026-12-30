"""Plan standalone labelled sample generation."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import nullcontext

from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.abstract_labelled_series_resolver import AbstractLabelledSeriesResolver
from pysatl_experiment.service.planning.checkpoint_range_planner import CheckpointRangePlanner
from pysatl_experiment.service.planning.experiment_plan_builder import ExperimentPlanBuilder
from pysatl_experiment.types.configuration.generation_only_experiment_config import GenerationOnlyExperimentConfig
from pysatl_experiment.types.planning.experiment_plan import AtomicScope, ExperimentPlan
from pysatl_experiment.types.planning.experiment_plan_item import ExperimentPlanItem
from pysatl_experiment.types.planning.generation_only_deletion_task import GenerationOnlyDeletionTask
from pysatl_experiment.types.planning.labelled_generation_task import LabelledGenerationTask


class GenerationOnlyExperimentPlanner(AbstractExperimentPlanner[GenerationOnlyExperimentConfig]):
    """Plan cleanup and missing intervals for a resolved labelled series."""

    def __init__(
        self,
        samples: AbstractGeneratedSampleDAO,
        resolver: AbstractLabelledSeriesResolver,
        *,
        atomic: AtomicScope = nullcontext,
    ) -> None:
        self._atomic = atomic
        self._checkpoints = CheckpointRangePlanner(samples)
        self._resolver = resolver

    @override
    def plan(self, config: GenerationOnlyExperimentConfig) -> ExperimentPlan:
        """Resolve parameter bounds before scheduling cleanup or missing intervals."""
        settings = config.generate
        series = self._resolver.resolve(config)
        empty = config.run_mode == "overwrite"
        with ExperimentPlanBuilder(atomic=self._atomic) as work:
            if empty:
                work.append(ExperimentPlanItem("delete", GenerationOnlyDeletionTask(config.experiment_name)))

            def generation_items() -> Iterator[ExperimentPlanItem]:
                for size in settings.sample_sizes:
                    query = GeneratedSampleQuery(
                        experiment_name=config.experiment_name,
                        series_id=series.series_id,
                        sample_size=size,
                        sample_index_start=0,
                        labelled_only=True,
                        sample_index_stop=settings.samples_count,
                    )
                    for gap in self._checkpoints.missing_samples(query, settings.write_batch_size, empty=empty):
                        yield ExperimentPlanItem(
                            "generate",
                            LabelledGenerationTask(
                                gap,
                                series.generator_spec,
                                settings.seed,
                                settings.write_batch_size,
                                settings.parallel_workers,
                                failure_policy=settings.failure_policy,
                                failure_threshold=settings.failure_threshold,
                                intervals=series.intervals,
                            ),
                        )

            work.extend(generation_items())
            if empty:
                work.seal_atomic_prefix()
            return work.build()
