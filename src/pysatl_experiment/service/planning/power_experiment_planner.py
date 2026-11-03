"""Prepare power work without writing catalog caches or experiment progress."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_calibration_identity_resolver import AbstractCalibrationIdentityResolver
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.service.planning.checkpoint_range_planner import CheckpointRangePlanner
from pysatl_experiment.service.planning.experiment_plan_builder import ExperimentPlanBuilder
from pysatl_experiment.types.configuration.power_experiment_config import PowerExperimentConfig
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan
from pysatl_experiment.types.planning.experiment_plan_item import ExperimentPlanItem
from pysatl_experiment.types.planning.generation_task import GenerationTask
from pysatl_experiment.types.planning.power_deletion_task import PowerDeletionTask
from pysatl_experiment.types.planning.power_report_task import PowerReportTask
from pysatl_experiment.types.planning.power_task import PowerTask
from pysatl_experiment.types.power.power_series import PowerSeries


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


class PowerExperimentPlanner(AbstractExperimentPlanner[PowerExperimentConfig]):
    """Resolve null and alternative metadata separately and reuse existing checkpoints."""

    def __init__(
        self,
        samples: AbstractGeneratedSampleDAO,
        generators: AbstractSampleGeneratorFactory,
        criteria: AbstractCriterionFactory,
        calibrations: AbstractCalibrationIdentityResolver,
    ) -> None:
        self._ranges = CheckpointRangePlanner(samples)
        self._generators, self._criteria, self._calibrations = generators, criteria, calibrations

    @override
    def plan(self, config: PowerExperimentConfig) -> ExperimentPlan:
        """Plan generation and one computation assignment without changing storage."""
        generators = {s.name: self._generators.resolve(s.distribution) for s in config.scenarios}
        series = self._series(config, generators)
        empty = config.run_mode == "overwrite"
        with ExperimentPlanBuilder() as work:
            if empty:
                work.append(ExperimentPlanItem("delete", PowerDeletionTask(config.experiment_name)))

            def generation_items() -> Iterator[ExperimentPlanItem]:
                generated: set[GeneratedSampleQuery] = set()
                for group in series:
                    query = group.samples
                    if query in generated:
                        continue
                    generated.add(query)
                    for missing in self._ranges.missing_samples(
                        query, config.execute.read_batch_size, empty=empty
                    ):
                        yield ExperimentPlanItem(
                            "generate",
                            GenerationTask(
                                missing,
                                generators[group.scenario_name],
                                config.generate.seed,
                                config.generate.write_batch_size,
                                config.generate.parallel_workers,
                            ),
                        )

            work.extend(generation_items())
            task = PowerTask(
                tuple(series),
                tuple(config.execute.significance_levels),
                config.execute.calibration_min_samples,
                config.execute.catalog_max_statistics,
                config.execute.read_batch_size,
                config.execute.write_batch_size,
                config.execute.parallel_workers,
            )
            work.append(ExperimentPlanItem("calculate_power", task))
            for report in config.reports:
                work.append(
                    ExperimentPlanItem(
                        "report",
                        PowerReportTask(
                            config.experiment_name, report, config.generate.seed, task.series, task.significance_levels
                        ),
                    )
                )
            return work.build()

    def _series(
        self, config: PowerExperimentConfig, generators: dict[str, ResolvedGeneratorSpec]
    ) -> tuple[PowerSeries, ...]:
        series: list[PowerSeries] = []
        for scenario in config.scenarios:
            null = self._generators.resolve(scenario.hypothesis)
            generator = generators[scenario.name]
            series_id = IndexedSampleGenerator.series_id_for(generator, config.generate.seed)
            for criterion in scenario.criteria:
                spec = self._criteria.resolve(scenario.hypothesis.distribution_type, criterion)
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
