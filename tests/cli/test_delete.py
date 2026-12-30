"""Permanent deletion by name, confirmation, isolation, and recoverable failures."""

import json
import sqlite3
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import create_autospec

import pytest
from click.testing import CliRunner
from sqlalchemy import Column, Integer, MetaData, Table, create_engine

from pysatl_experiment.cli.cli import cli
from pysatl_experiment.factory.provider import default_experiment_providers
from pysatl_experiment.persistence.abstract_experiment_deletion_dao import AbstractExperimentDeletionDAO
from pysatl_experiment.persistence.models import ExperimentExecution, ExperimentRegistration
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyExperimentDeletionDAO,
    SQLAlchemyExperimentExecutionDAO,
    SQLAlchemyExperimentIdentityDAO,
    SQLAlchemyExperimentRegistryDAO,
    SQLAlchemySchemaManager,
    SQLAlchemySessionManager,
)
from pysatl_experiment.service.deletion import ExperimentDeletionFacade
from pysatl_experiment.types.step_status import StepStatus


def register(tmp_path: Path, kind: str = "time_complexity") -> ExperimentRegistration:
    source = tmp_path / "config.json"
    source.write_text(json.dumps({"experiment_name": "target", "experiment_type": kind}), encoding="utf-8")
    record = ExperimentRegistration("target", kind, source, f"sqlite:///{tmp_path / 'data.sqlite'}")
    SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite").register(record)
    return record


def populate(record: ExperimentRegistration) -> None:
    sessions = SQLAlchemySessionManager(record.storage_connection)
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        history = SQLAlchemyExperimentExecutionDAO(sessions)
        for execution_id, name in enumerate(("target", "other"), 1):
            history.start(
                ExperimentExecution(
                    execution_id, name, record.experiment_type, record.config_path, "{}", datetime.now(timezone.utc)
                )
            )
            execution = history.read(execution_id)
            assert execution is not None
            history.record_step(execution, 0, "generate", StepStatus.DONE, 1, 0)
    finally:
        sessions.close()
    with sqlite3.connect(record.config_path.parent / "data.sqlite") as connection:
        connection.execute("CREATE TABLE shared_catalog (value INTEGER)")
        connection.execute("INSERT INTO shared_catalog VALUES (42)")
        for name in ("target", "other"):
            connection.execute("INSERT INTO experiment_identity VALUES (?, ?)", (name, record.experiment_type))
            connection.execute(
                "INSERT INTO generated_sample (experiment_name, series_id, sample_size, sample_index, sample_payload) "
                "VALUES (?, 'series', 1, 0, X'00')",
                (name,),
            )
            connection.execute(
                "INSERT INTO time_complexity_result VALUES (?, 'series', 1, 0, 'criterion', 'timing', 0, 0, 10, 1)",
                (name,),
            )
            connection.execute("INSERT INTO critical_value_reference VALUES (?, 'result', 'calculation')", (name,))
            connection.execute("INSERT INTO power_result VALUES (?, 'result', 1, 0)", (name,))
            connection.execute(
                "INSERT INTO power_calibration VALUES (?, 'calibration', '{}', '0.05', 10, NULL, 1.0)", (name,)
            )


@pytest.mark.parametrize("answer", ["n\n", "\n", ""])
def test_delete_requires_confirmation_without_mutation(tmp_path: Path, answer: str) -> None:
    record = register(tmp_path)
    populate(record)
    result = CliRunner().invoke(
        cli, ["--registry", str(tmp_path / "registry.sqlite"), "delete", "target"], input=answer
    )
    assert result.exit_code != 0
    assert "Delete this experiment?" in result.output
    assert record.config_path.exists()
    with sqlite3.connect(tmp_path / "data.sqlite") as connection:
        assert connection.execute("SELECT COUNT(*) FROM generated_sample").fetchone() == (2,)
    assert SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite").read("target") == record


@pytest.mark.parametrize("kind", ["time_complexity", "critical_value", "power"])
def test_delete_removes_all_owned_tables_and_file_but_preserves_other_data(tmp_path: Path, kind: str) -> None:
    record = register(tmp_path, kind)
    populate(record)
    report = tmp_path / "report.pdf"
    report.write_bytes(b"existing report")
    result = CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), "delete", "target"], input="y\n")
    assert result.exit_code == 0, result.output
    assert "Experiment deleted: target" in result.output
    assert not record.config_path.exists()
    assert report.read_bytes() == b"existing report"
    assert SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite").read("target") is None
    with sqlite3.connect(tmp_path / "data.sqlite") as connection:
        for table in (
            "generated_sample",
            "time_complexity_result",
            "power_result",
            "critical_value_reference",
            "power_calibration",
            "experiment_identity",
            "experiment_execution",
            "experiment_execution_step",
        ):
            assert connection.execute(f"SELECT experiment_name FROM {table}").fetchall() == [("other",)]
        assert connection.execute("SELECT value FROM shared_catalog").fetchall() == [(42,)]


def test_unknown_name_does_not_create_registry_or_prompt(tmp_path: Path) -> None:
    result = CliRunner().invoke(cli, ["--registry", str(tmp_path / "missing.sqlite"), "delete", "unknown"])
    assert result.exit_code != 0
    assert "Unknown experiment" in result.output
    assert "Delete this experiment?" not in result.output
    assert list(tmp_path.iterdir()) == []


def test_registry_rejects_kind_file_database_and_source_ownership_changes(tmp_path: Path) -> None:
    record = register(tmp_path)
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    registry.register(record)
    for changed in (
        replace(record, experiment_type="power"),
        replace(record, config_path=tmp_path / "another.json"),
        replace(record, storage_connection="sqlite:///another.sqlite"),
        replace(record, experiment_name="another"),
    ):
        with pytest.raises(ValueError, match="already"):
            registry.register(changed)
    assert registry.read("target") == record


def test_failed_deletion_keeps_file_and_registration_and_allows_retry(tmp_path: Path) -> None:
    record = register(tmp_path)
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    dao = create_autospec(AbstractExperimentDeletionDAO, instance=True)
    facade = ExperimentDeletionFacade(registry, {"time_complexity": dao})
    dao.delete.side_effect = OSError("database unavailable")
    with pytest.raises(OSError, match="unavailable"):
        facade.delete(record)
    assert record.config_path.exists()
    assert registry.read("target") == record
    with pytest.raises(ValueError, match="deletion is in progress"):
        registry.register(record)
    dao.delete.side_effect = None
    facade.delete(record)
    assert not record.config_path.exists()
    assert registry.read("target") is None


def test_replaced_configuration_is_not_deleted(tmp_path: Path) -> None:
    record = register(tmp_path)
    dao = create_autospec(AbstractExperimentDeletionDAO, instance=True)
    facade = ExperimentDeletionFacade(
        SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite"), {"time_complexity": dao}
    )
    record.config_path.write_text(
        '{"experiment_name": "another", "experiment_type": "time_complexity"}', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="another experiment"):
        facade.delete(record)
    dao.delete.assert_not_called()
    assert record.config_path.exists()


def test_missing_file_and_database_allow_cleanup_without_recreating_database(tmp_path: Path) -> None:
    record = register(tmp_path)
    record.config_path.unlink()
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    facade = ExperimentDeletionFacade(registry, default_experiment_providers().create_deletion_handlers())
    facade.delete(record)
    assert registry.read("target") is None
    assert not (tmp_path / "data.sqlite").exists()


def test_database_kind_is_immutable_until_permanent_deletion(tmp_path: Path) -> None:
    record = register(tmp_path)
    sessions = SQLAlchemySessionManager(record.storage_connection)
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        identities = SQLAlchemyExperimentIdentityDAO(sessions)
        identities.claim("target", "time_complexity")
        identities.claim("target", "time_complexity")
        with pytest.raises(ValueError, match="another experiment type"):
            identities.claim("target", "power")
    finally:
        sessions.close()
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    ExperimentDeletionFacade(registry, default_experiment_providers().create_deletion_handlers()).delete(record)
    sessions = SQLAlchemySessionManager(record.storage_connection)
    try:
        SQLAlchemyExperimentIdentityDAO(sessions).claim("target", "power")
    finally:
        sessions.close()


def test_owned_database_cleanup_rolls_back_all_tables_on_failure(tmp_path: Path) -> None:
    record = register(tmp_path)
    populate(record)
    with sqlite3.connect(tmp_path / "data.sqlite") as connection:
        connection.execute(
            "CREATE TRIGGER fail_delete BEFORE DELETE ON power_calibration BEGIN SELECT RAISE(ABORT, 'failure'); END"
        )
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    facade = ExperimentDeletionFacade(registry, default_experiment_providers().create_deletion_handlers())
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError, match="failure"):
        facade.delete(record)
    with sqlite3.connect(tmp_path / "data.sqlite") as connection:
        assert connection.execute("SELECT COUNT(*) FROM power_result").fetchone() == (2,)
    assert record.config_path.exists()
    assert registry.read("target") == record


def test_new_owned_table_can_be_registered_for_an_extension(tmp_path: Path) -> None:
    record = register(tmp_path, "extension")
    metadata = MetaData()
    from sqlalchemy import String

    table = Table("extension_data", metadata, Column("experiment_name", String), Column("value", Integer))
    engine = create_engine(record.storage_connection)
    try:
        sessions = SQLAlchemySessionManager(record.storage_connection)
        try:
            SQLAlchemySchemaManager(sessions, [table]).create_schema()
        finally:
            sessions.close()
        with engine.begin() as connection:
            connection.execute(table.insert(), [{"experiment_name": "target", "value": 1}])
        registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
        ExperimentDeletionFacade(registry, {"extension": SQLAlchemyExperimentDeletionDAO([table])}).delete(record)
        with engine.connect() as connection:
            assert connection.execute(table.select()).all() == []
    finally:
        engine.dispose()


def test_existing_config_can_be_registered_without_execution_and_kind_change_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "existing.yaml"
    source.write_text(
        "experiment_name: existing\nexperiment_type: time_complexity\nrun_mode: reuse\n"
        "storage_connection: sqlite:///data/results.sqlite\n"
        "generate: {seed: 1, samples_count: 1, sample_sizes: [8]}\n"
        "scenarios:\n  - name: normal\n    distribution: {distribution_type: normal}\n"
        "    criteria: [{criterion_code: SW}]\nexecute: {measurement: {mode: single_call}}\nreports: []\n",
        encoding="utf-8",
    )
    arguments = ["--registry", str(tmp_path / "registry.sqlite")]
    runner = CliRunner()
    result = runner.invoke(cli, [*arguments, "register", str(source)])
    assert result.exit_code == 0, result.output
    assert not (tmp_path / "data").exists()
    source.write_text(
        source.read_text(encoding="utf-8")
        .replace("experiment_type: time_complexity", "experiment_type: critical_value")
        .replace("execute: {measurement: {mode: single_call}}", "execute: {significance_levels: [0.05]}"),
        encoding="utf-8",
    )
    result = runner.invoke(cli, [*arguments, "run", str(source)])
    assert result.exit_code != 0
    assert "already bound" in result.output
    assert not (tmp_path / "data").exists()
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    record = registry.read("existing")
    assert record is not None and record.experiment_type == "time_complexity"


def test_invalid_configuration_is_not_registered(tmp_path: Path) -> None:
    source = tmp_path / "invalid.json"
    source.write_text('{"experiment_name": "invalid", "experiment_type": "time_complexity"}', encoding="utf-8")
    result = CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), "run", str(source)])
    assert result.exit_code != 0
    assert not (tmp_path / "registry.sqlite").exists()


def test_deletion_rejects_database_identity_mismatch(tmp_path: Path) -> None:
    record = register(tmp_path)
    populate(record)
    with sqlite3.connect(tmp_path / "data.sqlite") as connection:
        connection.execute("UPDATE experiment_identity SET experiment_type = 'power' WHERE experiment_name = 'target'")
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    facade = ExperimentDeletionFacade(registry, default_experiment_providers().create_deletion_handlers())
    with pytest.raises(ValueError, match="does not match"):
        facade.delete(record)
    with sqlite3.connect(tmp_path / "data.sqlite") as connection:
        assert connection.execute("SELECT COUNT(*) FROM power_result").fetchone() == (2,)
    assert record.config_path.exists()


def test_registration_changed_after_confirmation_cannot_delete_data(tmp_path: Path) -> None:
    record = register(tmp_path)
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    dao = create_autospec(AbstractExperimentDeletionDAO, instance=True)
    facade = ExperimentDeletionFacade(registry, {"time_complexity": dao})
    registry.begin_deletion(record)
    registry.remove(record)
    registry.register(replace(record, config_path=tmp_path / "replacement.json"))
    with pytest.raises(ValueError, match="changed since confirmation"):
        facade.delete(record)
    dao.delete.assert_not_called()
    assert record.config_path.exists()


def test_active_run_prevents_deletion_and_duplicate_runs_and_releases_on_failure(tmp_path: Path) -> None:
    record = register(tmp_path)
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    dao = create_autospec(AbstractExperimentDeletionDAO, instance=True)
    facade = ExperimentDeletionFacade(registry, {"time_complexity": dao})
    with pytest.raises(RuntimeError, match="run failure"), registry.execution(record):
        with pytest.raises(ValueError, match="running"):
            facade.delete(record)
        with pytest.raises(ValueError, match="already running"), registry.execution(record):
            pytest.fail("A concurrent run must not start")
        dao.delete.assert_not_called()
        raise RuntimeError("run failure")
    with registry.execution(record):
        assert registry.read("target") == record
    facade.delete(record)
    assert registry.read("target") is None


def test_stale_run_owner_does_not_prevent_recovery(tmp_path: Path) -> None:
    record = register(tmp_path)
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    with sqlite3.connect(tmp_path / "registry.sqlite") as connection:
        connection.execute(
            "UPDATE experiments SET state = 'running', owner_pid = ?, owner_started = -1 WHERE name = 'target'",
            (1,),
        )
    with registry.execution(record):
        assert registry.read("target") == record
    dao = create_autospec(AbstractExperimentDeletionDAO, instance=True)
    ExperimentDeletionFacade(registry, {"time_complexity": dao}).delete(record)
    assert registry.read("target") is None


def test_source_unlink_failure_keeps_registration_for_retry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    record = register(tmp_path)
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    dao = create_autospec(AbstractExperimentDeletionDAO, instance=True)
    facade = ExperimentDeletionFacade(registry, {"time_complexity": dao})
    original = Path.unlink

    def fail(path: Path, missing_ok: bool = False) -> None:
        raise PermissionError("configuration is read-only")

    monkeypatch.setattr(Path, "unlink", fail)
    with pytest.raises(PermissionError, match="read-only"):
        facade.delete(record)
    assert registry.read("target") == record
    assert record.config_path.exists()
    monkeypatch.setattr(Path, "unlink", original)
    facade.delete(record)
    assert registry.read("target") is None


def test_only_one_deletion_owner_can_clean_a_name(tmp_path: Path) -> None:
    record = register(tmp_path)
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    registry.begin_deletion(record)
    dao = create_autospec(AbstractExperimentDeletionDAO, instance=True)
    facade = ExperimentDeletionFacade(registry, {"time_complexity": dao})
    with pytest.raises(ValueError, match="deletion is already running"):
        facade.delete(record)
    dao.delete.assert_not_called()
    registry.release_deletion(record)
    facade.delete(record)
    assert not record.config_path.exists()


def test_confirmation_cannot_delete_a_new_registration_with_the_same_name_and_location(tmp_path: Path) -> None:
    record = register(tmp_path)
    registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
    registry.begin_deletion(record)
    registry.remove(record)
    newer = ExperimentRegistration(
        record.experiment_name, record.experiment_type, record.config_path, record.storage_connection
    )
    registry.register(newer)
    dao = create_autospec(AbstractExperimentDeletionDAO, instance=True)
    facade = ExperimentDeletionFacade(registry, {"time_complexity": dao})
    with pytest.raises(ValueError, match="changed since confirmation"):
        facade.delete(record)
    dao.delete.assert_not_called()
    assert registry.read("target") == newer
    assert record.config_path.exists()
