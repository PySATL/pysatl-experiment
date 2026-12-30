"""Read-only gap planning for empirical null distributions and critical bounds."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import nullcontext
from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_calibration_identity_resolver import AbstractCalibrationIdentityResolver
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.criterion.criterion_set_resolver import CriterionSetResolver
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.service.planning.checkpoint_range_planner import CheckpointRangePlanner
from pysatl_experiment.service.planning.experiment_plan_builder import ExperimentPlanBuilder
from pysatl_experiment.types.configuration.critical_value_experiment_config import CriticalValueExperimentConfig
from pysatl_experiment.types.critical_value.critical_value_series import CriticalValueSeries
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.planning.critical_value_deletion_task import CriticalValueDeletionTask
from pysatl_experiment.types.planning.critical_value_report_task import CriticalValueReportTask
from pysatl_experiment.types.planning.critical_value_task import CriticalValueTask
from pysatl_experiment.types.planning.experiment_plan import AtomicScope, ExperimentPlan
from pysatl_experiment.types.planning.experiment_plan_item import ExperimentPlanItem
from pysatl_experiment.types.planning.generation_task import GenerationTask


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


class CriticalValueExperimentPlanner(AbstractExperimentPlanner[CriticalValueExperimentConfig]):
    """Plan local work independently of the mutable shared library catalog."""

    def __init__(
        self,
        samples: AbstractGeneratedSampleDAO,
        generators: AbstractSampleGeneratorFactory,
        criteria: AbstractCriterionFactory,
        calibrations: AbstractCalibrationIdentityResolver,
        *,
        atomic: AtomicScope = nullcontext,
    ) -> None:
        self._atomic = atomic
        self._ranges = CheckpointRangePlanner(samples)
        self._generators = generators
        self._criteria = CriterionSetResolver(criteria)
        self._calibrations = calibrations

    @override
    def plan(self, config: CriticalValueExperimentConfig) -> ExperimentPlan:
        """Resolve all identities before DAO reads; never mutate stored data while planning."""
        generators = {scenario.name: self._generators.resolve(scenario.distribution) for scenario in config.scenarios}
        series = self._series(config, generators)
        empty = config.run_mode == "overwrite"
        with ExperimentPlanBuilder(atomic=self._atomic) as work:
            if empty:
                work.append(
                    ExperimentPlanItem(
                        "delete",
                        CriticalValueDeletionTask(config.experiment_name),
                    )
                )

            def generation_items() -> Iterator[ExperimentPlanItem]:
                generated: set[GeneratedSampleQuery] = set()
                for group in series:
                    query = group.samples
                    if query in generated:
                        continue
                    generated.add(query)
                    for missing in self._ranges.missing_samples(query, config.execute.read_batch_size, empty=empty):
                        yield ExperimentPlanItem(
                            "generate",
                            GenerationTask(
                                missing,
                                generators[group.scenario_name],
                                config.generate.seed,
                                config.generate.write_batch_size,
                                config.generate.parallel_workers,
                                config.generate.failure_policy,
                                config.generate.failure_threshold,
                                purpose=IndexedSampleGenerator.CALIBRATION,
                            ),
                        )

            work.extend(generation_items())
            if empty:
                work.seal_atomic_prefix()
            task = CriticalValueTask(
                series,
                tuple(config.execute.significance_levels),
                config.execute.read_batch_size,
                config.execute.catalog_max_statistics,
                config.execute.write_batch_size,
                config.execute.parallel_workers,
                config.execute.failure_policy,
                config.execute.failure_threshold,
            )
            work.append(ExperimentPlanItem("calculate_critical_values", task))
            for report in config.reports:
                work.append(
                    ExperimentPlanItem(
                        "report",
                        CriticalValueReportTask(config.experiment_name, report, task.series, task.significance_levels),
                    )
                )
            return work.build()

    def _series(
        self, config: CriticalValueExperimentConfig, generators: dict[str, ResolvedGeneratorSpec]
    ) -> tuple[CriticalValueSeries, ...]:
        series = []
        for scenario in config.scenarios:
            generator = generators[scenario.name]
            series_id = IndexedSampleGenerator.series_id_for(
                generator, config.generate.seed, purpose=IndexedSampleGenerator.CALIBRATION
            )
            hypothesis = scenario.hypothesis or scenario.distribution.distribution_type
            resolved = self._criteria.resolve(hypothesis, scenario.criteria, scenario_name=scenario.name)
            for spec in resolved:
                for size in config.generate.sample_sizes:
                    calibration = self._calibrations.resolve(spec, generator, size)
                    samples = GeneratedSampleQuery(
                        experiment_name=config.experiment_name,
                        series_id=series_id,
                        sample_size=size,
                        sample_index_start=0,
                        sample_index_stop=config.generate.samples_count,
                    )
                    series.append(
                        CriticalValueSeries(
                            scenario.name,
                            samples,
                            spec,
                            calibration,
                        )
                    )
        return tuple(series)
