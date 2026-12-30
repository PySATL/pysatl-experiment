"""Exercise selective Alembic initialization and refusal of legacy databases."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from click.testing import CliRunner, Result
from sqlalchemy import Column, Integer, MetaData, Table, event, inspect, text

from pysatl_experiment.cli import cli
from pysatl_experiment.factory.provider import GenerationOnlyExperimentProvider, TimeComplexityExperimentProvider
from pysatl_experiment.factory.runtime import SQLAlchemyExecutionHistoryFactory
from pysatl_experiment.persistence.sqlalchemy import SQLAlchemySchemaManager, SQLAlchemySessionManager, migrations
from pysatl_experiment.persistence.sqlalchemy.models import ExperimentRegistrationORM, ORMBase


@pytest.fixture(params=["sqlite", "postgres"])
def storage(tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[SQLAlchemySessionManager]:
    """Use a fresh file or an isolated PostgreSQL schema."""
    url = (
        f"sqlite:///{tmp_path / 'results.sqlite'}"
        if request.param == "sqlite"
        else request.getfixturevalue("postgres_connection")
    )
    sessions = SQLAlchemySessionManager(url)
    try:
        yield sessions
    finally:
        sessions.close()


def _url(sessions: SQLAlchemySessionManager) -> str:
    return sessions.engine.url.render_as_string(hide_password=False)


def _invoke(tmp_path: Path, *args: str) -> Result:
    return CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), *args], input="y\n")


def _config(tmp_path: Path, sessions: SQLAlchemySessionManager) -> Path:
    source = tmp_path / "run.json"
    assert _invoke(tmp_path, "init", str(source), "--type", "generation_only").exit_code == 0
    config = json.loads(source.read_text())
    config.update(experiment_name="training", storage_connection=_url(sessions))
    config["generate"].update(sample_sizes=[8], samples_count=2)
    source.write_text(json.dumps(config))
    return source


def test_selective_initialization_and_reuse(storage: SQLAlchemySessionManager, tmp_path: Path) -> None:
    source = _config(tmp_path, storage)
    with storage.engine.begin() as db:
        db.exec_driver_sql("CREATE TABLE shared_catalog (id INTEGER)")
        db.exec_driver_sql("INSERT INTO shared_catalog VALUES (42)")
    assert _invoke(tmp_path, "plan", str(source)).exit_code == 0
    assert inspect(storage.engine).get_table_names() == ["shared_catalog"]
    with SQLAlchemyExecutionHistoryFactory().open(_url(storage)):
        pass
    history = {"experiment_execution", "experiment_execution_step", "experiment_execution_scope"}
    initial = history | {"shared_catalog", "alembic_version"}
    assert set(inspect(storage.engine).get_table_names()) == initial
    for _ in range(2):
        result = _invoke(tmp_path, "run", str(source))
        assert result.exit_code == 0, result.output
    expected = initial | {"experiment_identity", "generated_sample"}
    assert set(inspect(storage.engine).get_table_names()) == expected
    SQLAlchemySchemaManager(storage, TimeComplexityExperimentProvider().owned_tables()).create_schema()
    assert set(inspect(storage.engine).get_table_names()) == expected | {"time_complexity_result"}
    with storage.engine.connect() as db:
        assert db.execute(text("SELECT count(*) FROM generated_sample")).scalar_one() == 2
        assert db.execute(text("SELECT count(*) FROM experiment_execution")).scalar_one() == 2
    assert _invoke(tmp_path, "delete", "training").exit_code == 0
    with storage.engine.connect() as db:
        assert MigrationContext.configure(db).get_current_heads() == ("0001_initial",)
        assert db.execute(text("SELECT id FROM shared_catalog")).scalar_one() == 42


@pytest.mark.parametrize("legacy", ["generated_sample", "labelled_sample", "future", "empty_version"])
def test_refuse_incompatible_storage_without_changes(
    storage: SQLAlchemySessionManager, tmp_path: Path, legacy: str
) -> None:
    source = _config(tmp_path, storage)
    with storage.engine.begin() as db:
        if legacy in {"future", "empty_version"}:
            db.exec_driver_sql("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)")
            if legacy == "future":
                db.exec_driver_sql("INSERT INTO alembic_version VALUES ('9999_unknown')")
        else:
            table = Table(legacy, MetaData(), Column("id", Integer, primary_key=True))
            table.create(db)
            db.execute(table.insert(), {"id": 7})
    before = inspect(storage.engine).get_table_names()
    assert _invoke(tmp_path, "validate", str(source)).exit_code == 0
    for action in ("plan", "run"):
        result = _invoke(tmp_path, action, str(source))
        assert result.exit_code != 0 and "Incompatible experiment database" in result.output
    assert not (tmp_path / "registry.sqlite").exists()
    assert _invoke(tmp_path, "register", str(source)).exit_code == 0
    for args in [("delete", "training"), ("runs", "recover", "training")]:
        result = _invoke(tmp_path, *args)
        assert result.exit_code != 0 and "Incompatible experiment database" in result.output
    assert source.exists()
    assert _invoke(tmp_path, "register", str(source)).exit_code == 0
    assert inspect(storage.engine).get_table_names() == before
    with storage.engine.connect() as db:
        if legacy in {"future", "empty_version"}:
            assert MigrationContext.configure(db).get_current_heads() == (
                ("9999_unknown",) if legacy == "future" else ()
            )
        else:
            assert db.execute(table.select()).scalar_one() == 7


def test_frozen_initial_revision_matches_orm(storage: SQLAlchemySessionManager) -> None:
    config = Config()
    config.set_main_option("script_location", str(Path(migrations.__file__).parent).replace("%", "%%"))
    assert [rev.revision for rev in ScriptDirectory.from_config(config).walk_revisions()] == ["0001_initial"]
    expected = MetaData()
    for table in ORMBase.metadata.tables.values():
        if table is not ExperimentRegistrationORM.__table__:
            table.to_metadata(expected)
    with storage.engine.begin() as db:
        config.attributes.update(connection=db, table_names=set(expected.tables))
        command.upgrade(config, "head")
        assert MigrationContext.configure(db).get_current_heads() == ("0001_initial",)
        assert compare_metadata(MigrationContext.configure(db), expected) == []


def test_failed_initialization_rolls_back_version_and_tables(storage: SQLAlchemySessionManager) -> None:
    extension = Table("extension", MetaData(), Column("id", Integer, primary_key=True))
    event.listen(extension, "before_create", lambda *args, **kwargs: pytest.fail("extension DDL failed"))
    tables = [*GenerationOnlyExperimentProvider().owned_tables(), extension]
    with pytest.raises(pytest.fail.Exception, match="extension DDL failed"):
        SQLAlchemySchemaManager(storage, tables).create_schema()
    assert inspect(storage.engine).get_table_names() == []


def test_concurrent_providers_initialize_once(storage: SQLAlchemySessionManager) -> None:
    first = GenerationOnlyExperimentProvider().owned_tables()
    second = TimeComplexityExperimentProvider().owned_tables()
    gate = Barrier(2, timeout=10)

    def initialize(manager: SQLAlchemySchemaManager) -> None:
        gate.wait()
        manager.create_schema()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(initialize, [SQLAlchemySchemaManager(storage, tables) for tables in (first, second)]))
    assert set(inspect(storage.engine).get_table_names()) == {
        "generated_sample",
        "time_complexity_result",
        "alembic_version",
    }
    with storage.engine.connect() as db:
        assert MigrationContext.configure(db).get_current_heads() == ("0001_initial",)


@pytest.mark.parametrize("name", ["labelled_sample", "generated_sample"])
def test_current_marker_cannot_hide_old_sample_tables(storage: SQLAlchemySessionManager, name: str) -> None:
    with SQLAlchemyExecutionHistoryFactory().open(_url(storage)):
        pass
    old = Table(name, MetaData(), Column("id", Integer, primary_key=True))
    old.create(storage.engine)
    before = inspect(storage.engine).get_table_names()
    manager = SQLAlchemySchemaManager(storage, TimeComplexityExperimentProvider().owned_tables())
    with pytest.raises(ValueError, match="Incompatible experiment database schema"):
        manager.create_schema()
    assert inspect(storage.engine).get_table_names() == before
