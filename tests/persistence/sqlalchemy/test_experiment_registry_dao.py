"""Registry ORM isolation and read-only access through SQLAlchemy."""

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError

from pysatl_experiment.persistence.models import ExperimentRegistration
from pysatl_experiment.persistence.sqlalchemy import SQLAlchemyExperimentRegistryDAO


def test_registry_initializes_only_its_own_table_and_reads_escaped_paths(tmp_path: Path) -> None:
    filename = "registry # %.sqlite" if os.name == "nt" else "registry ? # %.sqlite"
    path = tmp_path / filename
    registry = SQLAlchemyExperimentRegistryDAO(path)
    record = ExperimentRegistration("example", "power", tmp_path / "config.json", "sqlite://")
    assert registry.register(record) == record
    assert registry.read("example") == record
    assert registry.read_batch(limit=1).items == (record,)
    engine = create_engine(URL.create("sqlite", database=str(path)))
    try:
        assert inspect(engine).get_table_names() == ["experiments"]
    finally:
        engine.dispose()


def test_registry_read_does_not_initialize_an_existing_empty_database(tmp_path: Path) -> None:
    path = tmp_path / "empty.sqlite"
    path.touch()
    with pytest.raises(OperationalError, match="no such table"):
        SQLAlchemyExperimentRegistryDAO(path).read("example")
    assert path.read_bytes() == b""
