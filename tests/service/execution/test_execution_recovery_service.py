"""Verify ownership of recovery without opening any database."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from unittest.mock import create_autospec
from uuid import UUID, uuid4

import pytest

from pysatl_experiment.persistence import AbstractExecutionRecoveryDAO, AbstractExperimentRegistryDAO
from pysatl_experiment.persistence.models import ExecutionRecoveryResult, ExperimentRegistration
from pysatl_experiment.service.configuration import ConfigLoader
from pysatl_experiment.service.execution import ExecutionRecoveryService


def test_recovery_holds_lease_through_storage_failure(tmp_path: Path) -> None:
    """Pass the registered database and scope while locked and release on rollback."""
    registry = create_autospec(AbstractExperimentRegistryDAO, instance=True)
    storage = create_autospec(AbstractExecutionRecoveryDAO, instance=True)
    service = ExecutionRecoveryService(registry, storage, ConfigLoader())
    record = ExperimentRegistration("training", "generation_only", tmp_path / "source", "sqlite:///training.db")
    scope = uuid4()
    held = False

    @contextmanager
    def lease(name: str) -> Iterator[tuple[ExperimentRegistration, UUID]]:
        nonlocal held
        assert name == record.experiment_name
        held = True
        try:
            yield record, scope
        finally:
            held = False

    def fail(connection: str, name: str, kind: str, owner: UUID, instant: datetime) -> ExecutionRecoveryResult:
        assert held
        assert (connection, name, kind, owner) == (record.storage_connection, "training", "generation_only", scope)
        assert instant.tzinfo is not None
        raise RuntimeError("rollback")

    registry.recovery.side_effect = lease
    storage.recover.side_effect = fail
    with pytest.raises(RuntimeError, match="rollback"):
        service.recover("training")
    assert not held
