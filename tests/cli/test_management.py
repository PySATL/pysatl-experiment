"""Management commands, read-only planning, and recoverable configuration snapshots."""

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import create_autospec

import pytest
from click.testing import CliRunner, Result
from sqlalchemy.exc import OperationalError

from pysatl_experiment.cli import cli
from pysatl_experiment.persistence.models import ExperimentExecution
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyExperimentExecutionDAO,
    SQLAlchemyExperimentRegistryDAO,
    SQLAlchemyInspectionSessionFactory,
    SQLAlchemySchemaManager,
    SQLAlchemySessionManager,
)
from pysatl_experiment.service import AbstractExperimentCommandHandler
from pysatl_experiment.service.configuration import ExperimentCommandRegistry
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.registered_connection import runtime_connection
from pysatl_experiment.types.configuration import LoadedConfig, RawConfig


def invoke(tmp_path: Path, *arguments: str) -> Result:
    return CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), *arguments])


def initialize(tmp_path: Path, kind: str = "critical_value", suffix: str = ".json") -> Path:
    source = tmp_path / f"example{suffix}"
    result = invoke(tmp_path, "init", str(source), "--type", kind)
    assert result.exit_code == 0, result.output
    return source


@pytest.mark.parametrize("kind", ["time_complexity", "critical_value", "power"])
@pytest.mark.parametrize("suffix", [".json", ".yaml"])
def test_init_validate_and_plan_do_not_create_persistent_state(tmp_path: Path, kind: str, suffix: str) -> None:
    source = initialize(tmp_path, kind, suffix)
    initial = source.read_bytes()
    result = invoke(tmp_path, "validate", str(source), "--json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["valid"] is True
    result = invoke(tmp_path, "plan", str(source), "--environment-id", "inspection", "--json")
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["order"][0] in ("generate", "resolve_calibrations")
    assert payload["total_assignments"] > 0
    assert source.read_bytes() == initial
    assert set(tmp_path.iterdir()) == {source}


def test_init_refuses_existing_files_and_unknown_kinds(tmp_path: Path) -> None:
    source = initialize(tmp_path)
    initial = source.read_bytes()
    assert invoke(tmp_path, "init", str(source), "--type", "power").exit_code != 0
    assert source.read_bytes() == initial
    assert invoke(tmp_path, "init", str(tmp_path / "unknown.yaml"), "--type", "unknown").exit_code != 0
    assert invoke(tmp_path, "init", str(tmp_path / "unknown.txt"), "--type", "power").exit_code != 0
    assert set(tmp_path.iterdir()) == {source}


def test_empty_registry_and_history_are_read_without_creating_database(tmp_path: Path) -> None:
    assert json.loads(invoke(tmp_path, "list", "--json").stdout) == {"items": [], "next_cursor": None}
    assert not (tmp_path / "registry.sqlite").exists()
    source = initialize(tmp_path)
    assert invoke(tmp_path, "register", str(source)).exit_code == 0
    before = (tmp_path / "registry.sqlite").read_bytes()
    assert json.loads(invoke(tmp_path, "runs", "list", "example", "--json").stdout)["items"] == []
    assert json.loads(invoke(tmp_path, "show", "example", "--json").stdout)["latest_execution"] is None
    assert not (tmp_path / "data").exists()
    assert (tmp_path / "registry.sqlite").read_bytes() == before


def test_history_export_survives_missing_config_and_does_not_change_registration(tmp_path: Path) -> None:
    source = initialize(tmp_path)
    values = json.loads(source.read_text())
    values["generate"] = {"seed": 42, "samples_count": 3, "sample_sizes": [8]}
    values["reports"] = []
    source.write_text(json.dumps(values))
    result = invoke(tmp_path, "run", str(source), "--json")
    assert result.exit_code == 0, result.output
    identifier = json.loads(result.stdout)["execution_id"]
    assert isinstance(identifier, str)
    assert json.loads(invoke(tmp_path, "runs", "list", "example", "--json").stdout)["items"][0]["status"] == "succeeded"
    source.unlink()
    result = invoke(tmp_path, "runs", "show", "example", identifier, "--json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["configuration"]["generate"]["samples_count"] == 3
    exported = tmp_path / "restored.yaml"
    result = invoke(tmp_path, "config", "export", "example", "--execution", identifier, "--output", str(exported))
    assert result.exit_code == 0, result.output
    assert invoke(tmp_path, "validate", str(exported)).exit_code == 0
    assert (
        invoke(tmp_path, "config", "export", "example", "--execution", identifier, "--output", str(exported)).exit_code
        != 0
    )
    registration = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite").read("example")
    assert registration is not None and registration.config_path == source
    assert (
        json.loads(invoke(tmp_path, "show", "example", "--json").stdout)["latest_execution"]["execution_id"]
        == identifier
    )


def test_registered_history_checks_execution_ownership_and_selects_latest_start(tmp_path: Path) -> None:
    source = initialize(tmp_path)
    assert invoke(tmp_path, "register", str(source)).exit_code == 0
    url = f"sqlite:///{tmp_path / 'data/experiments.sqlite'}"
    (tmp_path / "data").mkdir()
    sessions = SQLAlchemySessionManager(url)
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        history = SQLAlchemyExperimentExecutionDAO(sessions)
        now = datetime.now(timezone.utc)
        for identifier, name, start in [
            (100, "example", now),
            (1, "example", now + timedelta(seconds=1)),
            (200, "other", now),
        ]:
            history.start(ExperimentExecution(identifier, name, "critical_value", source, "{}", start))
        database = tmp_path / "data/experiments.sqlite"
        before = database.read_bytes()
        assert (
            json.loads(invoke(tmp_path, "show", "example", "--json").stdout)["latest_execution"]["execution_id"] == "1"
        )
        assert invoke(tmp_path, "runs", "show", "example", "200").exit_code != 0
        first = json.loads(invoke(tmp_path, "runs", "list", "example", "--limit", "1", "--json").stdout)
        second = json.loads(
            invoke(tmp_path, "runs", "list", "example", "--cursor", first["next_cursor"], "--json").stdout
        )
        assert first["items"][0]["execution_id"] == "1"
        assert second["items"][0]["execution_id"] == "100"
        assert database.read_bytes() == before
    finally:
        sessions.close()


def test_registry_pagination_is_stable_and_nonmutating(tmp_path: Path) -> None:
    for name in ["b", "a", "c"]:
        result = invoke(tmp_path, "init", str(tmp_path / f"{name}.yaml"), "--type", "power")
        assert result.exit_code == 0, result.output
        assert invoke(tmp_path, "register", str(tmp_path / f"{name}.yaml")).exit_code == 0
    before = (tmp_path / "registry.sqlite").read_bytes()
    first = json.loads(invoke(tmp_path, "list", "--limit", "2", "--json").stdout)
    second = json.loads(invoke(tmp_path, "list", "--cursor", first["next_cursor"], "--json").stdout)
    assert [item["experiment_name"] for item in first["items"] + second["items"]] == ["a", "b", "c"]
    assert second["next_cursor"] is None
    assert (tmp_path / "registry.sqlite").read_bytes() == before


@pytest.mark.parametrize("category", ["types", "criteria", "generators", "templates"])
def test_catalogs_emit_json_without_creating_files(tmp_path: Path, category: str) -> None:
    result = invoke(tmp_path, "catalog", category, "--json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["items"]
    assert not tuple(tmp_path.iterdir())


def test_planning_reads_existing_checkpoints_and_preserves_database(tmp_path: Path) -> None:
    source = initialize(tmp_path)
    values = json.loads(source.read_text())
    values["generate"] = {"seed": 42, "samples_count": 3, "sample_sizes": [8]}
    values["reports"] = []
    source.write_text(json.dumps(values))
    assert invoke(tmp_path, "run", str(source), "--json").exit_code == 0
    database = tmp_path / "data/experiments.sqlite"
    before = database.read_bytes()
    payload = json.loads(invoke(tmp_path, "plan", str(source), "--json").stdout)
    assert "generate" not in payload["order"] and "calculate_statistics" not in payload["order"]
    assert payload["order"] == ["calculate_critical_values"]
    assert database.read_bytes() == before
    values["run_mode"] = "overwrite"
    source.write_text(json.dumps(values))
    payload = json.loads(invoke(tmp_path, "plan", str(source), "--json").stdout)
    assert payload["order"][0] == "delete" and "generate" in payload["order"]
    assert database.read_bytes() == before


def test_sqlite_inspection_uses_read_only_access_and_handles_special_path_characters(tmp_path: Path) -> None:
    database = tmp_path / "with # space.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE existing (value INTEGER)")
    with SQLAlchemyInspectionSessionFactory().open(f"sqlite:///{database}") as sessions:
        with sessions.session() as session:
            assert session.connection().exec_driver_sql("SELECT COUNT(*) FROM existing").scalar_one() == 0
            with pytest.raises(OperationalError, match="readonly"):
                session.connection().exec_driver_sql("INSERT INTO existing VALUES (1)")
    with SQLAlchemyInspectionSessionFactory().open(f"sqlite:///{tmp_path / 'readonly.sqlite'}") as sessions:
        assert sessions.engine is not None
    assert not (tmp_path / "readonly.sqlite").exists()


def test_unknown_kind_registration_is_open_and_not_a_fixed_union(tmp_path: Path) -> None:
    handler = create_autospec(AbstractExperimentCommandHandler, instance=True)
    registry = ExperimentCommandRegistry({"custom": handler})
    loaded = LoadedConfig(
        RawConfig({"experiment_type": "custom", "arbitrary_structure": [1, 2]}), tmp_path / "custom.json"
    )
    assert registry.select(loaded) is handler
    assert registry.kinds == ("custom",)
    with pytest.raises(ValueError, match="Unregistered"):
        registry.get("missing")


def test_version_and_error_messages_are_cli_friendly(tmp_path: Path) -> None:
    assert invoke(tmp_path, "--version").exit_code == 0
    result = invoke(tmp_path, "show", "missing")
    assert result.exit_code != 0 and "Unknown experiment" in result.stderr
    assert "Traceback" not in result.stderr


def test_invalid_components_and_corrupt_existing_database_fail_without_mutation(tmp_path: Path) -> None:
    source = initialize(tmp_path)
    values = json.loads(source.read_text())
    values["scenarios"][0]["criteria"][0]["criterion_code"] = "MISSING"
    source.write_text(json.dumps(values))
    assert invoke(tmp_path, "validate", str(source)).exit_code == 0
    assert invoke(tmp_path, "plan", str(source)).exit_code != 0
    assert not (tmp_path / "data").exists()
    values["scenarios"][0]["criteria"][0]["criterion_code"] = "SW"
    source.write_text(json.dumps(values))
    database = tmp_path / "data/experiments.sqlite"
    database.parent.mkdir()
    database.write_bytes(b"not a SQLite database")
    result = invoke(tmp_path, "plan", str(source))
    assert result.exit_code != 0 and "not a database" in result.stderr
    assert database.read_bytes() == b"not a SQLite database"
    assert not (tmp_path / "registry.sqlite").exists()


def test_plan_rejects_unsupported_timing_concurrency_without_starting_execution(tmp_path: Path) -> None:
    source = initialize(tmp_path, "time_complexity")
    values = json.loads(source.read_text())
    values["execute"]["measurement"]["concurrent_measurements"] = 2
    source.write_text(json.dumps(values))
    result = invoke(tmp_path, "plan", str(source))
    assert result.exit_code != 0 and "Concurrent measurements" in result.stderr
    assert set(tmp_path.iterdir()) == {source}


def test_debug_logging_does_not_mix_with_json_output(tmp_path: Path) -> None:
    log = tmp_path / "debug.log"
    result = CliRunner().invoke(
        cli,
        [
            "--registry",
            str(tmp_path / "registry.sqlite"),
            "--log-level",
            "DEBUG",
            "--log-file",
            str(log),
            "show",
            "missing",
            "--json",
        ],
    )
    assert result.exit_code != 0 and result.stdout == ""
    assert "Unknown experiment" in result.stderr
    assert "Command failed" in log.read_text()
    assert not (tmp_path / "registry.sqlite").exists()


def test_passwords_are_transient_and_registration_cannot_be_redirected(tmp_path: Path) -> None:
    source = initialize(tmp_path)
    values = json.loads(source.read_text())
    connection = "postgresql://analyst:fake%40value@db/demo?password=other-value&sslmode=require"
    values["storage_connection"] = connection
    source.write_text(json.dumps(values))
    result = invoke(tmp_path, "config", "show", str(source), "--json")
    assert result.exit_code == 0, result.output
    safe = "postgresql://analyst@db/demo?sslmode=require"
    assert json.loads(result.stdout)["storage_connection"] == safe
    assert invoke(tmp_path, "register", str(source)).exit_code == 0
    registry = tmp_path / "registry.sqlite"
    record = SQLAlchemyExperimentRegistryDAO(registry).read("example")
    assert record is not None and record.storage_connection == safe
    assert b"fake" not in registry.read_bytes() and b"other-value" not in registry.read_bytes()
    assert runtime_connection(ConfigLoader(), record) == connection
    values["storage_connection"] = connection.replace("@db/", "@elsewhere/")
    source.write_text(json.dumps(values))
    assert runtime_connection(ConfigLoader(), record) == safe


def test_legacy_history_password_is_removed_on_show_and_export(tmp_path: Path) -> None:
    source = initialize(tmp_path)
    assert invoke(tmp_path, "register", str(source)).exit_code == 0
    values = json.loads(source.read_text())
    values["storage_connection"] = "postgresql://reader:fake%40value@db/demo"
    (tmp_path / "data").mkdir()
    sessions = SQLAlchemySessionManager(f"sqlite:///{tmp_path / 'data/experiments.sqlite'}")
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        history = SQLAlchemyExperimentExecutionDAO(sessions)
        history.start(
            ExperimentExecution(10, "example", "critical_value", source, json.dumps(values), datetime.now(timezone.utc))
        )
    finally:
        sessions.close()
    for args in (("show", "example", "--json"), ("runs", "show", "example", "10", "--json")):
        shown = invoke(tmp_path, *args)
        assert shown.exit_code == 0, shown.output
        assert "fake" not in shown.output
    target = tmp_path / "export.json"
    result = invoke(tmp_path, "config", "export", "example", "--execution", "10", "--output", str(target))
    assert result.exit_code == 0, result.output
    assert json.loads(target.read_text())["storage_connection"] == "postgresql://reader@db/demo"
