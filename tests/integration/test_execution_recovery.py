"""Recover interrupted CLI executions without disturbing other histories."""

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from click.testing import CliRunner, Result
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError

from pysatl_experiment.cli import cli
from pysatl_experiment.persistence.models import ExperimentExecution, ExperimentRegistration
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyExecutionRecoveryDAO,
    SQLAlchemyExperimentExecutionDAO,
    SQLAlchemyExperimentRegistryDAO,
    SQLAlchemySchemaManager,
    SQLAlchemySessionManager,
)
from pysatl_experiment.persistence.sqlalchemy.models import ExecutionScopeORM, ExecutionStepORM
from pysatl_experiment.types.step_status import StepStatus


def invoke(registry: Path, *args: str) -> Result:
    """Invoke the CLI with an isolated registry."""
    return CliRunner().invoke(cli, ["--registry", str(registry), *args], input="y\n")


def test_recover_killed_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop inside the first processor after the running transition is committed."""
    locks = tmp_path / "locks"
    monkeypatch.setenv("PYSATL_EXPERIMENT_LOCK_DIRECTORY", str(locks))
    registry = tmp_path / "registry.sqlite"
    source = tmp_path / "training.json"
    assert invoke(registry, "init", str(source), "--type", "generation_only").exit_code == 0
    config = json.loads(source.read_text())
    config.update(storage_connection="sqlite:///training.sqlite", experiment_name="training")
    config["generate"].update(sample_sizes=[10, 20], samples_count=2, parallel_workers=1)
    source.write_text(json.dumps(config))
    ready = tmp_path / "ready"
    child = """
from pathlib import Path
from sys import argv
from time import sleep
from unittest.mock import patch
from pysatl_experiment.cli import cli
from pysatl_experiment.service.generation.labelled_sample_processor import LabelledSampleProcessor
with patch.object(LabelledSampleProcessor, "process", side_effect=lambda key: (Path(argv[1]).touch(), sleep(120))):
    cli(args=argv[2:])
"""
    args = [sys.executable, "-c", child, str(ready), "--registry", str(registry), "run", str(source)]
    recover = ("runs", "recover", "training", "--json")
    with subprocess.Popen(args) as process:
        try:
            deadline = time.monotonic() + 45
            while not ready.exists():
                assert process.poll() is None and time.monotonic() < deadline
                time.sleep(0.05)
            busy = invoke(registry, *recover)
            assert busy.exit_code != 0 and "already running" in busy.output
        finally:
            process.kill()
    foreign = tmp_path / "foreign.sqlite"
    assert invoke(foreign, "register", str(source)).exit_code == 0
    assert json.loads(invoke(foreign, *recover).stdout) == {"recovered": 0, "skipped": 1}
    with monkeypatch.context() as changed:
        changed.setenv("PYSATL_EXPERIMENT_LOCK_DIRECTORY", str(tmp_path / "other"))
        assert json.loads(invoke(registry, *recover).stdout) == {"recovered": 0, "skipped": 1}
    assert invoke(registry, "run", str(source)).exit_code == 0
    assert json.loads(invoke(registry, *recover).stdout) == {"recovered": 1, "skipped": 0}
    assert json.loads(invoke(registry, *recover).stdout) == {"recovered": 0, "skipped": 0}
    sessions = SQLAlchemySessionManager(f"sqlite:///{tmp_path / 'training.sqlite'}")
    try:
        attempts = SQLAlchemyExperimentExecutionDAO(sessions).read_batch("training").items
        assert sorted(item.status for item in attempts) == ["failed", "succeeded"]
        failed = next(item for item in attempts if item.status == "failed")
        assert failed.finished_at and failed.error and "recovered" in failed.error
        with sessions.session() as session:
            assert session.scalars(
                select(ExecutionStepORM.status)
                .where(ExecutionStepORM.execution_id == f"{failed.execution_id:039d}")
                .order_by(ExecutionStepORM.position)
            ).all() == ["failed", "pending"]
            assert session.scalar(text("SELECT count(*) FROM generated_sample")) == 4
        assert invoke(registry, "delete", "training").exit_code == 0
        with sessions.session() as session:
            assert session.scalar(select(func.count()).select_from(ExecutionScopeORM)) == 0
    finally:
        sessions.close()


@pytest.mark.parametrize("backend", ["sqlite", "postgres"])
def test_recovery_preserves_unowned_history(tmp_path: Path, request: pytest.FixtureRequest, backend: str) -> None:
    """Recover only matching attempts and retain all counters and terminal steps."""
    url = (
        f"sqlite:///{tmp_path / 'runs.sqlite'}"
        if backend == "sqlite"
        else request.getfixturevalue("postgres_connection")
    )
    sessions = SQLAlchemySessionManager(url)
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        dao = SQLAlchemyExperimentExecutionDAO(sessions)
        scope = uuid4()
        now = datetime.now(timezone.utc)
        for index, owner in enumerate([scope, None, uuid4(), scope], 1):
            attempt = ExperimentExecution(
                index, "example" if index != 4 else "other", "power", tmp_path / "config", "{}", now
            )
            dao.start(attempt, scope_id=owner)
            for position, status in enumerate(StepStatus):
                dao.record_step(attempt, position, "execute", status, 12, 2)
        result = SQLAlchemyExecutionRecoveryDAO().recover(url, "example", "power", scope, datetime.now(timezone.utc))
        assert (result.recovered, result.skipped) == (1, 2)
        for index in range(1, 5):
            saved = dao.read(index)
            assert saved and saved.status == ("failed" if index == 1 else "running")
            with sessions.session() as session:
                steps = session.scalars(
                    select(ExecutionStepORM)
                    .where(ExecutionStepORM.execution_id == f"{index:039d}")
                    .order_by(ExecutionStepORM.position)
                ).all()
                assert [step.status for step in steps] == [
                    "pending",
                    "failed" if index == 1 else "running",
                    "done",
                    "failed",
                ]
                assert all((step.tasks_total, step.tasks_failed) == (12, 2) for step in steps)
    finally:
        sessions.close()


def test_rollback_and_legacy_history(tmp_path: Path) -> None:
    """A failed step update rolls back the parent and old databases remain untouched."""
    url = f"sqlite:///{tmp_path / 'runs.sqlite'}"
    sessions = SQLAlchemySessionManager(url)
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        dao = SQLAlchemyExperimentExecutionDAO(sessions)
        scope = uuid4()
        now = datetime.now(timezone.utc)
        run = ExperimentExecution(1, "example", "power", tmp_path / "config", "{}", now)
        dao.start(run, scope_id=scope)
        dao.record_step(run, 0, "execute", StepStatus.RUNNING, 0, 0)
        recovery = SQLAlchemyExecutionRecoveryDAO()
        with sessions.engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TRIGGER reject_update BEFORE UPDATE ON experiment_execution_step "
                "BEGIN SELECT RAISE(ABORT, 'step failure'); END"
            )
        with pytest.raises(SQLAlchemyError, match="step failure"):
            recovery.recover(url, "example", "power", scope, now)
        assert dao.read(1) == run
        with sessions.engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE experiment_execution_scope")
        assert recovery.recover(url, "example", "power", scope, now).skipped == 1
        assert dao.read(1) == run
    finally:
        sessions.close()


def test_recovery_respects_registry_lifecycle(tmp_path: Path) -> None:
    """Do not create missing result storage or recover during pending deletion."""
    path = tmp_path / "registry.sqlite"
    database = tmp_path / "missing.sqlite"
    registry = SQLAlchemyExperimentRegistryDAO(path)
    args = ("runs", "recover", "example")
    assert invoke(path, *args).exit_code != 0
    assert not path.exists()
    record = registry.register(ExperimentRegistration("example", "power", tmp_path / "config", f"sqlite:///{database}"))
    assert invoke(path, *args).exit_code == 0
    assert not database.exists()
    with registry.recovery("example"):
        with pytest.raises(ValueError, match="already running"):
            registry.begin_deletion(record)
        with pytest.raises(ValueError, match="already running"), registry.execution(record):
            pytest.fail("execution acquired the recovery lock")
    registry.begin_deletion(record)
    registry.release_deletion(record)
    assert "deletion is in progress" in invoke(path, *args).output
