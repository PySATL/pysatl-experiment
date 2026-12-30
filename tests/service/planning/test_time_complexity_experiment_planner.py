"""Behavioral tests for read-only, gap-aware time complexity planning."""

from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from pysatl_experiment.exception import GeneratorResolutionError
from pysatl_experiment.factory import PysatlSampleGeneratorFactory, TimeComplexityExperimentFactory
from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.persistence.models import GeneratedSampleKey, TimeComplexityResultKey
from pysatl_experiment.service.generation import IndexedSampleGenerator
from pysatl_experiment.service.planning import (
    ConfigurationTimeComplexityIdentityService,
    ResolvedTimeComplexityIdentityService,
    TimeComplexityExperimentPlanner,
)
from pysatl_experiment.types.configuration import TimeComplexityExperimentConfig
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.configuration.scenario_config import ScenarioConfig
from pysatl_experiment.types.planning import (
    ExperimentPlan,
    GenerationTask,
    TimeComplexityDeletionTask,
    TimeComplexityMeasurementTask,
    TimeComplexityReportTask,
    TimeComplexityStepIds,
)

from .support import SavedKeys


def planned_samples(plan: ExperimentPlan) -> list[GeneratedSampleKey]:
    """Expand small planned intervals for assertions."""
    keys: list[GeneratedSampleKey] = []
    for item in plan.items:
        if not isinstance(item.task, GenerationTask):
            continue
        query = item.task.samples
        assert query.series_id is not None and query.sample_size is not None
        assert query.sample_index_start is not None and query.sample_index_stop is not None
        keys.extend(
            GeneratedSampleKey(query.experiment_name, query.series_id, query.sample_size, index)
            for index in range(query.sample_index_start, query.sample_index_stop)
        )
    return keys


def planned_results(plan: ExperimentPlan) -> list[TimeComplexityResultKey]:
    """Expand small measurement selections without performing measurements."""
    keys: list[TimeComplexityResultKey] = []
    for item in plan.items:
        if not isinstance(item.task, TimeComplexityMeasurementTask):
            continue
        for assignment in item.task.assignments:
            query = assignment.results
            samples = query.samples
            assert samples.series_id is not None and samples.sample_size is not None
            assert samples.sample_index_start is not None and samples.sample_index_stop is not None
            assert query.criterion_id is not None and query.measurement_id is not None
            assert query.process_run == item.task.process_run and query.repeat_index is not None
            for index in range(samples.sample_index_start, samples.sample_index_stop):
                sample = GeneratedSampleKey(samples.experiment_name, samples.series_id, samples.sample_size, index)
                keys.append(
                    TimeComplexityResultKey(
                        sample, query.criterion_id, query.measurement_id, item.task.process_run, query.repeat_index
                    )
                )
    return keys


@pytest.fixture
def planner(
    sample_dao: MagicMock, result_dao: MagicMock, identities: ConfigurationTimeComplexityIdentityService
) -> TimeComplexityExperimentPlanner:
    return TimeComplexityExperimentPlanner(
        sample_dao,
        result_dao,
        identities,
        generator_factory=PysatlSampleGeneratorFactory(),
        criterion_factory=PysatlCriterionFactory(),
    )


def test_empty_state_plans_all_work_in_dependency_order(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    sample_keys: list[GeneratedSampleKey],
    result_keys: list[TimeComplexityResultKey],
) -> None:
    plan = planner.plan(config)
    assert set(planned_samples(plan)) == set(sample_keys)
    assert set(planned_results(plan)) == set(result_keys)
    assert [item.step_id for item in plan.items] == [
        "generate",
        "measure_time",
        "measure_time",
        "report",
        "report",
    ]
    reports = [item.task for item in plan.items if isinstance(item.task, TimeComplexityReportTask)]
    assert [task.report for task in reports] == config.reports
    assert all(task.series[0].hypothesis == "normal" for task in reports)


def test_complete_state_only_plans_reports_and_consumes_all_key_pages(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    saved: SavedKeys,
    sample_keys: list[GeneratedSampleKey],
    result_keys: list[TimeComplexityResultKey],
    sample_dao: MagicMock,
    result_dao: MagicMock,
) -> None:
    saved.samples = sample_keys
    saved.results = result_keys
    plan = planner.plan(config)
    assert [item.step_id for item in plan.items] == ["report", "report"]
    assert any(call.kwargs["cursor"] is not None for call in sample_dao.read_keys_batch.call_args_list)
    assert any(call.kwargs["cursor"] is not None for call in result_dao.read_keys_batch.call_args_list)
    assert saved.samples == sample_keys and saved.results == result_keys


def test_partial_state_recovers_exact_sample_and_repeat_gaps(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    saved: SavedKeys,
    sample_keys: list[GeneratedSampleKey],
    result_keys: list[TimeComplexityResultKey],
) -> None:
    saved.samples = [sample_keys[0], sample_keys[2]]
    missing = TimeComplexityResultKey(sample_keys[1], result_keys[0].criterion_id, result_keys[0].measurement_id, 1, 0)
    saved.results = [key for key in result_keys if key != missing]
    plan = planner.plan(config)
    assert set(planned_samples(plan)) == {sample_keys[1], sample_keys[3]}
    assert planned_results(plan) == [missing]
    sessions = [item.task.process_run for item in plan.items if isinstance(item.task, TimeComplexityMeasurementTask)]
    assert sessions == [1]


def test_overwrite_ignores_predeletion_state_and_only_scopes_target_experiment(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    saved: SavedKeys,
    sample_keys: list[GeneratedSampleKey],
    result_keys: list[TimeComplexityResultKey],
    sample_dao: MagicMock,
    result_dao: MagicMock,
) -> None:
    saved.samples = sample_keys
    saved.results = result_keys
    plan = planner.plan(config.model_copy(update={"run_mode": "overwrite"}))
    deletion = plan.items[0].task
    assert isinstance(deletion, TimeComplexityDeletionTask)
    assert deletion.samples.query.experiment_name == config.experiment_name
    assert deletion.samples.query.series_id is None
    assert deletion.results.query.samples == deletion.samples.query
    assert set(planned_samples(plan)) == set(sample_keys)
    assert set(planned_results(plan)) == set(result_keys)
    sample_dao.read_keys_batch.assert_not_called()
    result_dao.read_keys_batch.assert_not_called()
    assert saved.samples == sample_keys and saved.results == result_keys


def test_duplicate_scenarios_share_work_but_keep_report_labels(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    sample_keys: list[GeneratedSampleKey],
    result_keys: list[TimeComplexityResultKey],
) -> None:
    duplicate = config.scenarios[0].model_copy(update={"name": "same-distribution"})
    plan = planner.plan(config.model_copy(update={"scenarios": [config.scenarios[0], duplicate]}))
    assert len(planned_samples(plan)) == len(sample_keys)
    assert len(planned_results(plan)) == len(result_keys)
    report = plan.items[-1].task
    assert isinstance(report, TimeComplexityReportTask)
    assert [series.scenario_name for series in report.series] == ["normal", "same-distribution"]


def test_scenario_associations_are_preserved_without_cartesian_product(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    identities: ConfigurationTimeComplexityIdentityService,
) -> None:
    second = ScenarioConfig(
        name="laplace",
        hypothesis="normal",
        distribution=DistributionConfig(distribution_type="laplace", distribution_params={"t": 0.0, "s": 1.0}),
        criteria=[CriterionConfig(criterion_code="RJ", parameters={})],
    )
    plan = planner.plan(config.model_copy(update={"scenarios": [config.scenarios[0], second]}))
    for item in plan.items:
        if isinstance(item.task, TimeComplexityMeasurementTask):
            for assignment in item.task.assignments:
                expected_code = (
                    "RJ"
                    if assignment.results.samples.series_id
                    == identities.create_series_id(second.distribution, config.generate.seed)
                    else "SW"
                )
                assert assignment.criterion_spec.criterion_code == expected_code
                assert assignment.criterion_spec.hypothesis == "normal"
    assert len(planned_samples(plan)) == 8
    assert len(planned_results(plan)) == 32


def test_saved_keys_outside_configuration_do_not_suppress_work(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    saved: SavedKeys,
    sample_keys: list[GeneratedSampleKey],
    result_keys: list[TimeComplexityResultKey],
) -> None:
    saved.samples = [replace(sample_keys[0], experiment_name="other"), replace(sample_keys[0], sample_index=4)]
    saved.results = [replace(result_keys[0], repeat_index=2), replace(result_keys[0], measurement_id="other")]
    plan = planner.plan(config)
    assert set(planned_samples(plan)) == set(sample_keys)
    assert set(planned_results(plan)) == set(result_keys)


def test_planning_limits_key_queries_to_bounded_windows(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    sample_dao: MagicMock,
    result_dao: MagicMock,
) -> None:
    planner.plan(config)
    for call in sample_dao.read_keys_batch.call_args_list:
        query = call.args[0]
        assert query.sample_index_stop - query.sample_index_start <= config.execute.read_batch_size
        assert call.kwargs["limit"] == config.execute.read_batch_size
    for call in result_dao.read_keys_batch.call_args_list:
        query = call.args[0]
        assert query.samples.sample_index_stop - query.samples.sample_index_start <= config.execute.read_batch_size
        assert query.process_run is not None and query.repeat_index is not None


def test_plan_is_repeatable_and_can_be_empty(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    saved: SavedKeys,
    sample_keys: list[GeneratedSampleKey],
    result_keys: list[TimeComplexityResultKey],
) -> None:
    assert planner.plan(config) == planner.plan(config)
    saved.samples = sample_keys
    saved.results = result_keys
    assert planner.plan(config.model_copy(update={"reports": []})).items == ()


def test_factory_supplies_planner_with_injected_dependencies_and_step_registrations(
    config: TimeComplexityExperimentConfig,
    sample_dao: MagicMock,
    result_dao: MagicMock,
    identities: ConfigurationTimeComplexityIdentityService,
) -> None:
    factory = TimeComplexityExperimentFactory(
        sample_dao=sample_dao,
        result_dao=result_dao,
        identity_service=identities,
        generator_factory=PysatlSampleGeneratorFactory(),
        criterion_factory=PysatlCriterionFactory(),
        step_ids=TimeComplexityStepIds(generation="custom-generation"),
    )
    plan = factory.create_planner(config).plan(config)
    assert plan.items[0].step_id == "custom-generation"


def test_dao_failures_propagate_without_mutation(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    sample_dao: MagicMock,
) -> None:
    sample_dao.read_keys_batch.side_effect = RuntimeError("read failed")
    with pytest.raises(RuntimeError, match="read failed"):
        planner.plan(config)
    sample_dao.delete.assert_not_called()
    sample_dao.write_batch.assert_not_called()


def test_increasing_sample_count_reuses_existing_samples_and_measurements(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    saved: SavedKeys,
    sample_keys: list[GeneratedSampleKey],
    result_keys: list[TimeComplexityResultKey],
) -> None:
    saved.samples = sample_keys
    saved.results = result_keys
    extended = config.model_copy(update={"generate": config.generate.model_copy(update={"samples_count": 6})})
    plan = planner.plan(extended)
    assert {key.sample_index for key in planned_samples(plan)} == {4, 5}
    assert len(planned_results(plan)) == 8
    assert {key.sample_key.sample_index for key in planned_results(plan)} == {4, 5}


def test_changed_measurement_protocol_reuses_samples_but_recalculates_timings(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    saved: SavedKeys,
    sample_keys: list[GeneratedSampleKey],
    result_keys: list[TimeComplexityResultKey],
) -> None:
    saved.samples = sample_keys
    saved.results = result_keys
    measurement = config.execute.measurement.model_copy(update={"warmup_calls": 10})
    changed = config.model_copy(update={"execute": config.execute.model_copy(update={"measurement": measurement})})
    plan = planner.plan(changed)
    assert planned_samples(plan) == []
    assert len(planned_results(plan)) == 16
    assert set(planned_results(plan)).isdisjoint(result_keys)


def test_changed_generation_seed_selects_a_new_sample_series(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    saved: SavedKeys,
    sample_keys: list[GeneratedSampleKey],
    result_keys: list[TimeComplexityResultKey],
) -> None:
    saved.samples = sample_keys
    saved.results = result_keys
    changed = config.model_copy(update={"generate": config.generate.model_copy(update={"seed": 43})})
    plan = planner.plan(changed)
    assert len(planned_samples(plan)) == 4
    assert set(planned_samples(plan)).isdisjoint(sample_keys)
    assert len(planned_results(plan)) == 16
    assert set(planned_results(plan)).isdisjoint(result_keys)


def test_resolved_generation_shares_defaults_and_matches_planned_series(
    config: TimeComplexityExperimentConfig, sample_dao: MagicMock, result_dao: MagicMock
) -> None:
    generators = PysatlSampleGeneratorFactory()
    identities = ResolvedTimeComplexityIdentityService(
        generators,
        criterion_factory=PysatlCriterionFactory(),
        measurement_environment="test-environment",
    )
    implicit = config.scenarios[0].model_copy(update={"distribution": DistributionConfig(distribution_type="normal")})
    explicit = config.scenarios[0].model_copy(update={"name": "explicit-defaults"})
    config = config.model_copy(update={"scenarios": [implicit, explicit]})
    planner = TimeComplexityExperimentPlanner(
        sample_dao,
        result_dao,
        identities,
        generator_factory=PysatlSampleGeneratorFactory(),
        criterion_factory=PysatlCriterionFactory(),
    )
    plan = planner.plan(config)
    spec = generators.resolve(implicit.distribution)
    generator = IndexedSampleGenerator(
        generators.create(spec), spec, config.generate.seed, purpose=IndexedSampleGenerator.MEASUREMENT
    )
    samples = planned_samples(plan)
    assert len(samples) == config.generate.samples_count
    assert {sample.series_id for sample in samples} == {generator.series_id}


def test_unresolvable_generator_fails_before_reading_or_mutating_storage(
    config: TimeComplexityExperimentConfig, sample_dao: MagicMock, result_dao: MagicMock
) -> None:
    generators = PysatlSampleGeneratorFactory()
    identities = ResolvedTimeComplexityIdentityService(
        generators,
        criterion_factory=PysatlCriterionFactory(),
        measurement_environment="test-environment",
    )
    scenario = config.scenarios[0].model_copy(update={"distribution": DistributionConfig(distribution_type="unknown")})
    planner = TimeComplexityExperimentPlanner(
        sample_dao,
        result_dao,
        identities,
        generator_factory=PysatlSampleGeneratorFactory(),
        criterion_factory=PysatlCriterionFactory(),
    )
    with pytest.raises(GeneratorResolutionError):
        planner.plan(config.model_copy(update={"scenarios": [scenario], "run_mode": "overwrite"}))
    sample_dao.read_keys_batch.assert_not_called()
    result_dao.read_keys_batch.assert_not_called()
    sample_dao.delete.assert_not_called()
    result_dao.delete.assert_not_called()


def test_planned_generation_persists_and_recovers_a_missing_sample(
    config: TimeComplexityExperimentConfig,
    sample_dao: MagicMock,
    result_dao: MagicMock,
    identities: ConfigurationTimeComplexityIdentityService,
    saved: SavedKeys,
) -> None:
    from collections.abc import Sequence

    from pysatl_experiment.persistence.models import GeneratedSample

    records: dict[GeneratedSampleKey, GeneratedSample] = {}

    def write(items: Sequence[GeneratedSample]) -> None:
        for item in items:
            records[item.key] = item
            if item.key not in saved.samples:
                saved.samples.append(item.key)

    sample_dao.write_batch.side_effect = write
    factory = TimeComplexityExperimentFactory(
        sample_dao=sample_dao,
        result_dao=result_dao,
        identity_service=identities,
        generator_factory=PysatlSampleGeneratorFactory(),
        criterion_factory=PysatlCriterionFactory(),
    )
    planner = factory.create_planner(config)
    steps = factory.create_steps(config)
    for item in planner.plan(config).items:
        if isinstance(item.task, GenerationTask):
            assert item.task.write_batch_size == config.generate.write_batch_size
            steps[item.step_id].execute(item.task)
    assert len(records) == config.generate.samples_count
    assert not planned_samples(planner.plan(config))
    key = next(iter(records))
    original = records.pop(key)
    saved.samples.remove(key)
    recovery = planner.plan(config)
    assert planned_samples(recovery) == [key]
    for item in recovery.items:
        if isinstance(item.task, GenerationTask):
            steps[item.step_id].execute(item.task)
    assert records[key] == original


def test_unknown_criterion_fails_before_dao_reads(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    sample_dao: MagicMock,
    result_dao: MagicMock,
) -> None:
    from pysatl_experiment.exception import CriterionResolutionError

    scenario = config.scenarios[0].model_copy(update={"criteria": [CriterionConfig(criterion_code="unknown")]})
    with pytest.raises(CriterionResolutionError):
        planner.plan(config.model_copy(update={"scenarios": [scenario]}))
    sample_dao.read_keys_batch.assert_not_called()
    result_dao.read_keys_batch.assert_not_called()


def test_measurement_assignments_keep_the_resolved_criterion_snapshot(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
) -> None:
    factory = PysatlCriterionFactory()
    expected = factory.resolve("normal", config.scenarios[0].criteria[0])
    tasks = [item.task for item in planner.plan(config).items if isinstance(item.task, TimeComplexityMeasurementTask)]
    assert tasks
    for task in tasks:
        assert isinstance(task, TimeComplexityMeasurementTask)
        for assignment in task.assignments:
            assert assignment.criterion_spec == expected
            assert assignment.results.criterion_id == expected.criterion_id


def test_large_empty_reuse_plan_keeps_only_maximal_ranges(
    planner: TimeComplexityExperimentPlanner,
    config: TimeComplexityExperimentConfig,
    sample_dao: MagicMock,
    result_dao: MagicMock,
) -> None:
    count, page_size = 1_000_000, 10_000
    config = config.model_copy(
        update={
            "generate": config.generate.model_copy(update={"samples_count": count}),
            "execute": config.execute.model_copy(update={"read_batch_size": page_size}),
        }
    )
    plan = planner.plan(config)
    generations = [item.task for item in plan.items if isinstance(item.task, GenerationTask)]
    measurements = [item.task for item in plan.items if isinstance(item.task, TimeComplexityMeasurementTask)]
    assert len(generations) == 1
    assert (generations[0].samples.sample_index_start, generations[0].samples.sample_index_stop) == (0, count)
    assert len(measurements) == config.execute.measurement.process_runs
    for task in measurements:
        assert len(task.assignments) == config.execute.measurement.repeats_per_sample
        assert all(
            (assignment.results.samples.sample_index_start, assignment.results.samples.sample_index_stop) == (0, count)
            for assignment in task.assignments
        )
    assert sample_dao.read_keys_batch.call_count == count // page_size
    assert result_dao.read_keys_batch.call_count == (
        count // page_size * config.execute.measurement.process_runs * config.execute.measurement.repeats_per_sample
    )
    sample_dao.read_batch.assert_not_called()
    result_dao.read_batch.assert_not_called()
