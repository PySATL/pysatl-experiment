"""Durable calculation references, atomic retries, and scoped cleanup."""

from dataclasses import replace
from pathlib import Path

import pytest

from pysatl_experiment.persistence.models import CriticalValueResultReference
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyCriticalValueReferenceDAO,
    SQLAlchemySchemaManager,
    SQLAlchemySessionManager,
)


def test_references_survive_reopen_and_conflicting_batches_are_atomic(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'bounds.sqlite'}"
    sessions = SQLAlchemySessionManager(url)
    original = CriticalValueResultReference("experiment", "first", "calculation")
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        dao = SQLAlchemyCriticalValueReferenceDAO(sessions)
        dao.write_batch([original, original])
        dao.write_batch([replace(original, experiment_name="other")])
        with pytest.raises(ValueError, match="Conflicting"):
            dao.write_batch([replace(original, work_id="second"), replace(original, calculation_id="conflict")])
        assert dao.read("experiment", "second") is None
        assert dao.read("experiment", "first") == original
    finally:
        sessions.close()
    reopened = SQLAlchemySessionManager(url)
    try:
        dao = SQLAlchemyCriticalValueReferenceDAO(reopened)
        assert dao.read("experiment", "first") == original
        dao.delete("experiment")
        assert dao.read("experiment", "first") is None
        assert dao.read("other", "first") == replace(original, experiment_name="other")
    finally:
        reopened.close()
