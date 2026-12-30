"""Prepare time complexity work from configuration and saved logical keys."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import nullcontext
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.exception.generator_resolution_error import GeneratorResolutionError
from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.abstract_time_complexity_result_dao import AbstractTimeComplexityResultDAO
from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.queries.generated_sample_delete_scope import GeneratedSampleDeleteScope
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.persistence.queries.time_complexity_result_delete_scope import TimeComplexityResultDeleteScope
from pysatl_experiment.persistence.queries.time_complexity_result_query import TimeComplexityResultQuery
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.abstract_time_complexity_identity_service import AbstractTimeComplexityIdentityService
from pysatl_experiment.service.criterion.criterion_set_resolver import CriterionSetResolver
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.service.planning.experiment_plan_builder import ExperimentPlanBuilder
from pysatl_experiment.service.planning.missing_range_planner import MissingRangePlanner
from pysatl_experiment.types.configuration.time_complexity_experiment_config import TimeComplexityExperimentConfig
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.planning.experiment_plan import AtomicScope, ExperimentPlan
from pysatl_experiment.types.planning.experiment_plan_item import ExperimentPlanItem
from pysatl_experiment.types.planning.generation_task import GenerationTask
from pysatl_experiment.types.planning.time_complexity_deletion_task import TimeComplexityDeletionTask
from pysatl_experiment.types.planning.time_complexity_measurement_assignment import TimeComplexityMeasurementAssignment
from pysatl_experiment.types.planning.time_complexity_measurement_task import TimeComplexityMeasurementTask
from pysatl_experiment.types.planning.time_complexity_report_series import TimeComplexityReportSeries
from pysatl_experiment.types.planning.time_complexity_report_task import TimeComplexityReportTask
from pysatl_experiment.types.planning.time_complexity_step_ids import TimeComplexityStepIds


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


class TimeComplexityExperimentPlanner(AbstractExperimentPlanner[TimeComplexityExperimentConfig]):
    """Plan cleanup, generation, session measurements, and sequential reports.

    Planning only reads logical keys. Each existence query covers a bounded
    sample-index window and, for timings, one process session and repeat. Memory
    for saved keys is bounded by read_batch_size; the resulting plan contains
    range descriptions whose number depends on the fragmentation of missing work.
    """

    def __init__(
        self,
        sample_dao: AbstractGeneratedSampleDAO,
        result_dao: AbstractTimeComplexityResultDAO,
        identity_service: AbstractTimeComplexityIdentityService,
        *,
        generator_factory: AbstractSampleGeneratorFactory,
        criterion_factory: AbstractCriterionFactory,
        step_ids: TimeComplexityStepIds | None = None,
        atomic: AtomicScope = nullcontext,
    ) -> None:
        self._atomic = atomic
        self._generators = generator_factory
        self._criteria = CriterionSetResolver(criterion_factory)
        self._samples = sample_dao
        self._results = result_dao
        self._identities = identity_service
        self._steps = step_ids if step_ids is not None else TimeComplexityStepIds()

    @override
    def plan(self, config: TimeComplexityExperimentConfig) -> ExperimentPlan:
        """Reuse exact saved keys, or plan against empty state after overwrite."""
        if config.execute.measurement.concurrent_measurements != 1:
            raise ValueError("Concurrent measurements are not implemented; use concurrent_measurements=1")
        empty = config.run_mode == "overwrite"
        measurement_id = self._identities.create_measurement_id(config.execute.measurement)
        specs = {scenario.name: self._generators.resolve(scenario.distribution) for scenario in config.scenarios}
        series = self._report_series(config, measurement_id, specs)
        with ExperimentPlanBuilder(atomic=self._atomic) as work:
            if empty:
                samples = GeneratedSampleQuery(experiment_name=config.experiment_name)
                work.append(
                    ExperimentPlanItem(
                        self._steps.deletion,
                        TimeComplexityDeletionTask(
                            results=TimeComplexityResultDeleteScope(TimeComplexityResultQuery(samples=samples)),
                            samples=GeneratedSampleDeleteScope(samples),
                        ),
                    )
                )
            work.extend(self._generation_items(config, series, specs, empty))
            if empty:
                work.seal_atomic_prefix()
            for item in self._measurement_items(config, series, empty, work):
                work.append(item)
            for report in config.reports:
                work.append(
                    ExperimentPlanItem(
                        self._steps.report,
                        TimeComplexityReportTask(
                            config.experiment_name,
                            report,
                            series,
                            config.execute.measurement,
                            config.execute.read_batch_size,
                        ),
                    )
                )
            return work.build()

    def _report_series(
        self, config: TimeComplexityExperimentConfig, measurement_id: str, specs: dict[str, ResolvedGeneratorSpec]
    ) -> tuple[TimeComplexityReportSeries, ...]:
        series: list[TimeComplexityReportSeries] = []
        for scenario in config.scenarios:
            series_id = self._identities.create_series_id(scenario.distribution, config.generate.seed)
            if series_id != IndexedSampleGenerator.series_id_for(
                specs[scenario.name], config.generate.seed, purpose=IndexedSampleGenerator.MEASUREMENT
            ):
                raise GeneratorResolutionError("Identity service does not match the resolved generator specification")
            hypothesis = (
                scenario.hypothesis if scenario.hypothesis is not None else scenario.distribution.distribution_type
            )
            resolved = self._criteria.resolve(hypothesis, scenario.criteria, scenario_name=scenario.name)
            for criterion, spec in zip(scenario.criteria, resolved, strict=True):
                criterion_id = self._identities.create_criterion_id(hypothesis, criterion)
                if criterion_id != spec.criterion_id:
                    raise ValueError("Criterion identity does not match the resolved specification")
                for size in config.generate.sample_sizes:
                    samples = GeneratedSampleQuery(
                        experiment_name=config.experiment_name,
                        series_id=series_id,
                        sample_size=size,
                        sample_index_start=0,
                        sample_index_stop=config.generate.samples_count,
                    )
                    query = TimeComplexityResultQuery(
                        samples=samples, criterion_id=criterion_id, measurement_id=measurement_id
                    )
                    series.append(
                        TimeComplexityReportSeries(
                            scenario.name, hypothesis, scenario.distribution, criterion, query, spec
                        )
                    )
        return tuple(series)

    def _generation_items(
        self,
        config: TimeComplexityExperimentConfig,
        series: tuple[TimeComplexityReportSeries, ...],
        specs: dict[str, ResolvedGeneratorSpec],
        empty: bool,
    ) -> Iterator[ExperimentPlanItem]:
        seen: set[GeneratedSampleQuery] = set()
        for group in series:
            query = group.results.samples
            if query in seen:
                continue
            seen.add(query)
            for missing in self._missing_sample_ranges(query, empty, config.execute.read_batch_size):
                yield ExperimentPlanItem(
                    self._steps.generation,
                    GenerationTask(
                        missing,
                        specs[group.scenario_name],
                        config.generate.seed,
                        config.generate.write_batch_size,
                        config.generate.parallel_workers,
                        config.generate.failure_policy,
                        config.generate.failure_threshold,
                        purpose=IndexedSampleGenerator.MEASUREMENT,
                    ),
                )

    def _measurement_items(
        self,
        config: TimeComplexityExperimentConfig,
        series: tuple[TimeComplexityReportSeries, ...],
        empty: bool,
        work: ExperimentPlanBuilder,
    ) -> Iterator[ExperimentPlanItem]:
        measurement = config.execute.measurement
        for process_run in range(measurement.process_runs):
            assignments = work.snapshot(self._measurement_assignments(config, series, empty, process_run))
            if assignments:
                yield ExperimentPlanItem(
                    self._steps.measurement,
                    TimeComplexityMeasurementTask(
                        process_run,
                        measurement,
                        assignments,
                        config.execute.read_batch_size,
                        config.execute.write_batch_size,
                    ),
                )

    def _measurement_assignments(
        self,
        config: TimeComplexityExperimentConfig,
        series: tuple[TimeComplexityReportSeries, ...],
        empty: bool,
        process_run: int,
    ) -> Iterator[TimeComplexityMeasurementAssignment]:
        seen: set[TimeComplexityResultQuery] = set()
        for group in series:
            if group.results in seen:
                continue
            seen.add(group.results)
            for repeat in range(config.execute.measurement.repeats_per_sample):
                query = replace(group.results, process_run=process_run, repeat_index=repeat)
                for missing in self._missing_result_ranges(query, empty, config.execute.read_batch_size):
                    yield TimeComplexityMeasurementAssignment(missing, group.criterion_spec)

    def _missing_sample_ranges(
        self, query: GeneratedSampleQuery, empty: bool, limit: int
    ) -> Iterator[GeneratedSampleQuery]:
        return MissingRangePlanner.plan(query, limit, self._sample_indices, empty)

    def _sample_indices(self, query: GeneratedSampleQuery, cursor: str | None, limit: int) -> DataBatch[int]:
        page = self._samples.read_keys_batch(query, cursor=cursor, limit=limit)
        return DataBatch(tuple(key.sample_index for key in page.items), page.next_cursor)

    def _result_indices(
        self, query: TimeComplexityResultQuery, samples: GeneratedSampleQuery, cursor: str | None, limit: int
    ) -> DataBatch[int]:
        page = self._results.read_keys_batch(replace(query, samples=samples), cursor=cursor, limit=limit)
        return DataBatch(tuple(key.sample_key.sample_index for key in page.items), page.next_cursor)

    def _missing_result_ranges(
        self, query: TimeComplexityResultQuery, empty: bool, limit: int
    ) -> Iterator[TimeComplexityResultQuery]:
        for missing in MissingRangePlanner.plan(query.samples, limit, partial(self._result_indices, query), empty):
            yield replace(query, samples=missing)
