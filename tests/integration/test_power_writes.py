"""Concurrent immutable power writes against independent database sessions."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from threading import Barrier, local

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from pysatl_experiment.persistence.models import PowerCalibration, PowerResult
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyPowerResultDAO,
    SQLAlchemySchemaManager,
    SQLAlchemySessionManager,
)
from pysatl_experiment.types.critical_value import CalibrationIdentity


@pytest.fixture(params=["sqlite", "postgres"])
def power_sessions(tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[SQLAlchemySessionManager]:
    """Create isolated tables and a session factory shared by concurrent writers."""
    url = (
        f"sqlite:///{tmp_path / 'power.db'}"
        if request.param == "sqlite"
        else request.getfixturevalue("postgres_connection")
    )
    sessions = SQLAlchemySessionManager(url)
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        yield sessions
    finally:
        sessions.close()


@pytest.mark.parametrize("calibrations", [False, True], ids=["aggregate", "calibration"])
@pytest.mark.parametrize("conflict", [False, True], ids=["retry", "conflict"])
def test_concurrent_power_writes(power_sessions: SQLAlchemySessionManager, calibrations: bool, conflict: bool) -> None:
    """Race the first inserts and verify the losing batch leaves no partial writes."""
    sessions = power_sessions
    rendezvous = Barrier(2, timeout=10)
    worker = local()

    def synchronize(statement: str) -> None:
        if statement.startswith("INSERT") and not getattr(worker, "started", False):
            worker.started = True
            rendezvous.wait()

    event.listen(sessions.engine, "before_cursor_execute", lambda conn, cur, sql, params, ctx, many: synchronize(sql))
    dao = SQLAlchemyPowerResultDAO(sessions)
    base = PowerCalibration(CalibrationIdentity("test", (), "{}", 8, "left"), Decimal("0.05"), 100, 1.0, None)
    # Both private rows sort before the contested key, so a rollback must undo a write.
    candidates = [replace(base, significance_level=Decimal(level)) for level in ("0.05", "0.1", "0.2")]
    *prefixes, base = sorted(candidates, key=lambda item: item.calibration_id)
    result = PowerResult("power", "shared", 10, 3)

    def write(index: int) -> None:
        delta = index if conflict else 0
        if calibrations:
            prefix = prefixes[index]
            shared = replace(base, source_count=100 + delta)
            dao.write_calibrations("power", [prefix, shared] if conflict else [shared])
        else:
            extra = replace(result, result_id=str(index))
            aggregate = replace(result, rejected_count=3 + delta)
            dao.write_batch([extra, aggregate] if conflict else [aggregate])

    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(write, index) for index in range(2)]
    winners = [index for index, job in enumerate(jobs) if job.exception() is None]
    if conflict:
        assert len(winners) == 1
        loser = 1 - winners[0]
        with pytest.raises(ValueError, match="Conflicting"):
            jobs[loser].result()
        if calibrations:
            missing = prefixes[loser]
            assert dao.read_calibration("power", missing.calibration_id) is None
        else:
            assert dao.read("power", str(loser)) is None
    else:
        for job in jobs:
            job.result()
    if calibrations:
        assert dao.read_calibration("power", base.calibration_id) == replace(base, source_count=100 + winners[0])
    else:
        assert dao.read("power", "shared") == replace(result, rejected_count=3 + winners[0])


def test_other_unique_constraints_propagate(power_sessions: SQLAlchemySessionManager) -> None:
    """Only a collision on the checkpoint identity can be an idempotent retry."""
    with power_sessions.engine.begin() as connection:
        connection.exec_driver_sql("CREATE UNIQUE INDEX test_counts ON power_result (samples_count)")
    dao = SQLAlchemyPowerResultDAO(power_sessions)
    first = PowerResult("power", "first", 10, 3)
    dao.write_batch([first])
    with pytest.raises(IntegrityError):
        dao.write_batch([replace(first, result_id="other")])
    assert dao.read("power", "other") is None
