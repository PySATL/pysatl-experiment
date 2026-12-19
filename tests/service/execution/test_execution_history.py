"""Durable running records, failure outcomes, and immutable configuration snapshots."""

from contextlib import AbstractContextManager
from pathlib import Path
from unittest.mock import create_autospec

import pytest

from pysatl_experiment.exception import ExperimentExecutionError
from pysatl_experiment.factory import AbstractExperimentFactory, AbstractExperimentRuntimeFactory
from pysatl_experiment.factory.runtime import SQLAlchemyExecutionHistoryFactory
from pysatl_experiment.persistence import AbstractExperimentExecutionDAO
from pysatl_experiment.persistence.sqlalchemy import SQLAlchemyExperimentExecutionDAO, SQLAlchemySessionManager
from pysatl_experiment.service import AbstractExperimentExecutor
from pysatl_experiment.service.configuration import TimeComplexityConfigParser
from pysatl_experiment.service.execution import ConfiguredExperimentRunner
from pysatl_experiment.types.configuration import RawConfig, TimeComplexityExperimentConfig
from pysatl_experiment.types.configuration.loaded_config import LoadedConfig
from pysatl_experiment.types.planning import ExperimentPlan


@pytest.fixture
def loaded(tmp_path: Path) -> LoadedConfig:
    return LoadedConfig(
        RawConfig(
            {
                "experiment_type": "time_complexity",
                "experiment_name": "history",
                "run_mode": "reuse",
                "storage_connection": f"sqlite:///{tmp_path / 'history.sqlite'}",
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
        ),
        tmp_path / "config.yaml",
    )


@pytest.mark.parametrize("stage", ["success", "runtime", "planner", "plan", "steps", "execute", "close", "interrupt"])
def test_history_is_committed_before_runtime_and_finalized_on_every_outcome(loaded: LoadedConfig, stage: str) -> None:
    runtime = create_autospec(AbstractExperimentRuntimeFactory, instance=True)
    factory = create_autospec(AbstractExperimentFactory, instance=True)
    executor = create_autospec(AbstractExperimentExecutor, instance=True)
    factory.create_steps.return_value = {}
    factory.create_planner.return_value.plan.return_value = ExperimentPlan()
    url = loaded.raw.get("storage_connection")
    assert isinstance(url, str)
    sessions = SQLAlchemySessionManager(url)
    history = SQLAlchemyExperimentExecutionDAO(sessions)

    def open_history(config: TimeComplexityExperimentConfig) -> AbstractContextManager[AbstractExperimentExecutionDAO]:
        return SQLAlchemyExecutionHistoryFactory().open(config.storage_connection)

    def acquire() -> AbstractExperimentFactory[TimeComplexityExperimentConfig]:
        records = history.read_batch("history").items
        assert len(records) == 1
        assert records[0].status == "running"
        assert records[0].finished_at is None
        if stage == "runtime":
            raise RuntimeError("runtime failure")
        return factory

    runtime.open_history.side_effect = open_history
    runtime.open.return_value.__enter__.side_effect = acquire
    targets = {
        "planner": factory.create_planner,
        "plan": factory.create_planner.return_value.plan,
        "steps": factory.create_steps,
        "execute": executor.execute,
        "close": runtime.open.return_value.__exit__,
        "interrupt": executor.execute,
    }
    if stage in targets:
        targets[stage].side_effect = KeyboardInterrupt() if stage == "interrupt" else RuntimeError(f"{stage} failure")
    runner = ConfiguredExperimentRunner(TimeComplexityConfigParser(), runtime, executor)
    try:
        if stage == "success":
            result = runner.run(loaded)
            saved = history.read(result.execution_id)
            assert saved is not None and saved.status == "succeeded" and saved.error is None
            assert factory.create_steps.call_args.kwargs["execution_id"] == result.execution_id
        elif stage == "interrupt":
            with pytest.raises(KeyboardInterrupt):
                runner.run(loaded)
        else:
            with pytest.raises(ExperimentExecutionError, match=f"{stage} failure") as failure:
                runner.run(loaded)
            assert isinstance(failure.value.__cause__, RuntimeError)
            assert history.read(failure.value.execution_id) is not None
        saved = history.read_batch("history").items[0]
        assert saved.source_path == loaded.source_path
        assert '"sample_sizes":[8]' in saved.configuration_json
        assert saved.finished_at is not None and saved.finished_at >= saved.started_at
        if stage != "success":
            assert saved.status == "failed" and saved.error is not None
            assert "Traceback" in saved.error
    finally:
        sessions.close()


def test_step_history_distinguishes_repeated_assignments(loaded: LoadedConfig) -> None:
    from sqlalchemy import select

    from pysatl_experiment.persistence.sqlalchemy.models.execution_step_orm import ExecutionStepORM
    from pysatl_experiment.service import AbstractExperimentStep, AbstractItemProcessor, AbstractItemWriter
    from pysatl_experiment.service.batch import BatchRunner, SequenceItemReader
    from pysatl_experiment.service.execution import ProgressExperimentExecutor, SequentialExperimentExecutor
    from pysatl_experiment.types.planning import ExperimentPlanItem, ExperimentTask

    runtime = create_autospec(AbstractExperimentRuntimeFactory, instance=True)
    url = loaded.raw.get("storage_connection")
    assert isinstance(url, str)
    runtime.open_history.return_value = SQLAlchemyExecutionHistoryFactory().open(url)
    factory = runtime.open.return_value.__enter__.return_value
    item = ExperimentPlanItem("work", ExperimentTask())
    factory.create_planner.return_value.plan.return_value = ExperimentPlan((item, item, item))
    step = create_autospec(AbstractExperimentStep, instance=True)
    processor = create_autospec(AbstractItemProcessor, instance=True)
    processor.process.side_effect = [1, ValueError("processor failure")]

    def execute(task: ExperimentTask) -> None:
        BatchRunner().run(
            SequenceItemReader([1]), create_autospec(AbstractItemWriter, instance=True), processor=processor
        )

    step.execute.side_effect = execute
    factory.create_steps.return_value = {"work": step}
    executor = ProgressExperimentExecutor(SequentialExperimentExecutor())
    with pytest.raises(ExperimentExecutionError, match="processor failure"):
        ConfiguredExperimentRunner(TimeComplexityConfigParser(), runtime, executor).run(loaded)
    sessions = SQLAlchemySessionManager(url)
    try:
        with sessions.session() as session:
            rows = session.scalars(select(ExecutionStepORM).order_by(ExecutionStepORM.position))
            assert [(row.status, row.tasks_total, row.tasks_failed) for row in rows] == [
                ("done", 1, 0),
                ("failed", 1, 1),
                ("pending", 0, 0),
            ]
    finally:
        sessions.close()


def test_failed_attempt_does_not_persist_database_password(loaded: LoadedConfig) -> None:
    raw = loaded.raw.to_dict()
    raw["storage_connection"] = "postgresql://reader:fake%40value@db/demo"
    runtime = create_autospec(AbstractExperimentRuntimeFactory, instance=True)
    history = runtime.open_history.return_value.__enter__.return_value
    runtime.open.side_effect = RuntimeError("fake@value fake%40value")
    runner = ConfiguredExperimentRunner(
        TimeComplexityConfigParser(), runtime, create_autospec(AbstractExperimentExecutor, instance=True)
    )
    with pytest.raises(ExperimentExecutionError) as failure:
        runner.run(LoadedConfig(RawConfig(raw), loaded.source_path))
    assert "fake" not in str(failure.value)
    assert "fake" not in history.start.call_args.args[0].configuration_json
    saved = history.finish.call_args.args[0]
    assert "fake" not in saved.configuration_json
    assert "fake" not in saved.error
