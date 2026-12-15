"""Plan ordering, preflight registration validation, and explicit cleanup."""

from pathlib import Path
from unittest.mock import create_autospec

import pytest

from pysatl_experiment.persistence import AbstractGeneratedSampleDAO, AbstractTimeComplexityResultDAO
from pysatl_experiment.persistence.queries import (
    GeneratedSampleDeleteScope,
    GeneratedSampleQuery,
    TimeComplexityResultDeleteScope,
    TimeComplexityResultQuery,
)
from pysatl_experiment.service import AbstractExperimentStep
from pysatl_experiment.service.deletion import TimeComplexityDeletionStep
from pysatl_experiment.service.execution import SequentialExperimentExecutor
from pysatl_experiment.types.planning import (
    ExperimentPlan,
    ExperimentPlanItem,
    ExperimentTask,
    TimeComplexityDeletionTask,
)


def test_executor_preserves_plan_order_and_stops_on_failure() -> None:
    first = create_autospec(AbstractExperimentStep, instance=True)
    second = create_autospec(AbstractExperimentStep, instance=True)
    events: list[str] = []
    first.execute.side_effect = lambda task: events.append("first")

    def fail(task: ExperimentTask) -> None:
        events.append("second")
        raise RuntimeError("step failure")

    second.execute.side_effect = fail
    task = ExperimentTask()
    plan = ExperimentPlan(
        (ExperimentPlanItem("first", task), ExperimentPlanItem("second", task), ExperimentPlanItem("first", task))
    )
    with pytest.raises(RuntimeError, match="step failure"):
        SequentialExperimentExecutor().execute(plan, {"first": first, "second": second})
    assert events == ["first", "second"]


def test_executor_tracks_step_lifecycle_statuses() -> None:
    from pysatl_experiment.configuration.models.step_status import StepStatus

    first = create_autospec(AbstractExperimentStep, instance=True)
    second = create_autospec(AbstractExperimentStep, instance=True)
    second.execute.side_effect = RuntimeError("step failure")
    task = ExperimentTask()
    plan = ExperimentPlan((ExperimentPlanItem("first", task), ExperimentPlanItem("second", task)))
    executor = SequentialExperimentExecutor()

    with pytest.raises(RuntimeError, match="step failure"):
        executor.execute(plan, {"first": first, "second": second})

    assert executor.step_statuses == {"first": StepStatus.DONE, "second": StepStatus.FAILED}


def test_executor_marks_all_steps_done_on_success() -> None:
    from pysatl_experiment.configuration.models.step_status import StepStatus

    step = create_autospec(AbstractExperimentStep, instance=True)
    task = ExperimentTask()
    plan = ExperimentPlan((ExperimentPlanItem("known", task), ExperimentPlanItem("known", task)))
    executor = SequentialExperimentExecutor()

    executor.execute(plan, {"known": step})

    assert executor.step_statuses == {"known": StepStatus.DONE}


def test_unknown_step_is_rejected_before_any_execution() -> None:
    step = create_autospec(AbstractExperimentStep, instance=True)
    plan = ExperimentPlan(
        (ExperimentPlanItem("known", ExperimentTask()), ExperimentPlanItem("unknown", ExperimentTask()))
    )
    with pytest.raises(ValueError, match="Unregistered"):
        SequentialExperimentExecutor().execute(plan, {"known": step})
    step.execute.assert_not_called()


def test_deletion_orders_dao_calls_and_does_not_delete_samples_after_result_failure() -> None:
    samples = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    results = create_autospec(AbstractTimeComplexityResultDAO, instance=True)
    query = GeneratedSampleQuery(experiment_name="target")
    task = TimeComplexityDeletionTask(
        TimeComplexityResultDeleteScope(TimeComplexityResultQuery(samples=query)), GeneratedSampleDeleteScope(query)
    )
    events: list[str] = []
    results.delete.side_effect = lambda scope: events.append("results")
    samples.delete.side_effect = lambda scope: events.append("samples")
    step = TimeComplexityDeletionStep(samples, results)
    step.execute(task)
    assert events == ["results", "samples"]
    results.delete.assert_called_once_with(task.results)
    samples.delete.assert_called_once_with(task.samples)
    samples.delete.reset_mock()
    results.delete.side_effect = RuntimeError("delete failure")
    with pytest.raises(RuntimeError):
        step.execute(task)
    samples.delete.assert_not_called()


def test_run_service_accepts_new_kind_through_registration(tmp_path: Path) -> None:
    from pysatl_experiment.context import ExperimentRunContext
    from pysatl_experiment.service import AbstractExperimentRunHandler
    from pysatl_experiment.service.execution import ExperimentRunService
    from pysatl_experiment.types.configuration import RawConfig
    from pysatl_experiment.types.configuration.raw_config_source import RawConfigSource
    from pysatl_experiment.types.execution import ExperimentRunResult

    handler = create_autospec(AbstractExperimentRunHandler, instance=True)
    expected = ExperimentRunResult(123, "succeeded")
    handler.run.return_value = expected
    service = ExperimentRunService({"extension": handler})
    raw = RawConfig({"experiment_type": "extension", "arbitrary": {"own_schema": True}})
    assert service.run(ExperimentRunContext(RawConfigSource(raw, tmp_path))) == expected
    loaded = handler.run.call_args.args[0]
    assert loaded.raw.to_dict() == raw.to_dict()
    assert loaded.source_path.parent == tmp_path


def test_failed_execution_closes_runtime(tmp_path: Path) -> None:
    from pysatl_experiment.factory import AbstractExperimentFactory, AbstractExperimentRuntimeFactory
    from pysatl_experiment.service import AbstractExperimentExecutor
    from pysatl_experiment.service.configuration import TimeComplexityConfigParser
    from pysatl_experiment.service.execution import ConfiguredExperimentRunner
    from pysatl_experiment.types.configuration import RawConfig
    from pysatl_experiment.types.configuration.loaded_config import LoadedConfig

    runtime = create_autospec(AbstractExperimentRuntimeFactory, instance=True)
    factory = create_autospec(AbstractExperimentFactory, instance=True)
    runtime.open.return_value.__enter__.return_value = factory
    factory.create_steps.return_value = {}
    factory.create_planner.return_value.plan.return_value = ExperimentPlan()
    executor = create_autospec(AbstractExperimentExecutor, instance=True)
    executor.execute.side_effect = RuntimeError("execution failed")
    raw = RawConfig(
        {
            "experiment_type": "time_complexity",
            "experiment_name": "test",
            "run_mode": "reuse",
            "storage_connection": "sqlite:///:memory:",
            "generate": {"seed": 1, "samples_count": 1, "sample_sizes": [8]},
            "scenarios": [
                {
                    "name": "normal",
                    "distribution": {"distribution_type": "normal"},
                    "criteria": [{"criterion_code": "SW"}],
                }
            ],
            "execute": {"measurement": {"mode": "single_call"}},
            "reports": [],
        }
    )
    runner = ConfiguredExperimentRunner(TimeComplexityConfigParser(), runtime, executor)
    with pytest.raises(RuntimeError, match="execution failed"):
        runner.run(LoadedConfig(raw, tmp_path / "config.yaml"))
    runtime.open.return_value.__exit__.assert_called_once()
