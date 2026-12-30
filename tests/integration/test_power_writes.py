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


def test_execution_bindings_follow_reuse_and_rollback(power_sessions: SQLAlchemySessionManager, tmp_path: Path) -> None:
    """Pin exact results across reuse, later failures, and changed backend revisions."""
    import json
    from datetime import timedelta
    from unittest.mock import patch

    from click.testing import CliRunner
    from sqlalchemy import select

    from pysatl_experiment.cli import cli
    from pysatl_experiment.persistence.models import PowerExecutionResult
    from pysatl_experiment.persistence.sqlalchemy import (
        SQLAlchemyExperimentExecutionDAO,
        SQLAlchemyPowerExecutionResultDAO,
    )
    from pysatl_experiment.persistence.sqlalchemy.models import EfficiencyResultORM, PowerExecutionResultORM
    from pysatl_experiment.service.power.power_series_resolver import PowerSeriesResolver

    url = power_sessions.engine.url.render_as_string(hide_password=False)
    registry = str(tmp_path / "registry.db")
    config = tmp_path / "power.json"
    efficiency = tmp_path / "fit.json"
    bindings = SQLAlchemyPowerExecutionResultDAO(power_sessions)
    history = SQLAlchemyExperimentExecutionDAO(power_sessions)

    def run(path: Path) -> int:
        result = CliRunner().invoke(cli, ["--registry", registry, "run", str(path), "--json"])
        assert result.exit_code == 0, result.output
        return int(json.loads(result.stdout)["execution_id"])

    def power(sizes: list[int], mode: str = "reuse") -> tuple[PowerExecutionResult, ...]:
        config.write_text(
            json.dumps(
                {
                    "experiment_type": "power",
                    "experiment_name": "power",
                    "storage_connection": url,
                    "run_mode": mode,
                    "generate": {"seed": 42, "sample_sizes": sizes, "samples_count": 300},
                    "scenarios": [
                        {
                            "name": "control",
                            "hypothesis": {"distribution_type": "normal"},
                            "distribution": {"distribution_type": "normal"},
                            "criteria": [{"criterion_code": "SW"}],
                        }
                    ],
                    "execute": {"significance_levels": [0.2], "calibration_min_samples": 300, "write_batch_size": 1},
                }
            )
        )
        execution_id = run(config)
        return tuple(bindings.iterate("power", execution_id, "control", Decimal("0.20")))

    first = power([8, 12])
    repeated = power([8, 12])
    extended = power([8, 12, 16])
    assert len(first) == len(repeated) == 2 and len(extended) == 3
    assert len({rows[0].execution_id for rows in (first, repeated, extended)}) == 3
    assert [r.result_id for r in first] == [r.result_id for r in repeated] == [r.result_id for r in extended[:2]]
    latest = history.latest("power")
    assert latest and latest.execution_id == extended[0].execution_id
    failed = replace(
        latest, execution_id=1, started_at=latest.started_at + timedelta(seconds=1), status="running", finished_at=None
    )
    history.start(failed)
    history.finish(replace(failed, status="failed", error="failed", finished_at=failed.started_at))
    running = replace(failed, execution_id=2, started_at=failed.started_at + timedelta(seconds=1))
    history.start(running)
    assert history.latest("power") == running
    assert history.latest("power", successful_only=True) == latest

    efficiency.write_text(
        json.dumps(
            {
                "experiment_type": "efficiency",
                "experiment_name": "fit",
                "storage_connection": url,
                "run_mode": "reuse",
                "power_experiment": "power",
                "scenario": "control",
                "significance_levels": [0.2],
                "min_power": 0,
            }
        )
    )
    with patch.object(PowerSeriesResolver, "resolve", side_effect=AssertionError("Source was re-resolved")):
        run(efficiency)
    with power_sessions.session() as session:
        estimate = session.scalars(select(EfficiencyResultORM)).one()
        assert int(estimate.source_execution_id) == latest.execution_id
        assert [p["result_id"] for p in json.loads(estimate.estimate_json)["points"]] == [r.result_id for r in extended]

    def interrupted() -> Iterator[PowerExecutionResult]:
        yield replace(first[0], execution_id=2)
        raise ValueError("incomplete curve")

    with pytest.raises(ValueError, match="incomplete curve"):
        bindings.write(interrupted(), batch_size=1)
    assert not tuple(bindings.iterate("power", 2, "control", Decimal("0.2")))
    history.finish(replace(running, status="failed", error="failed", finished_at=running.started_at))
    replaced = power([8, 12, 16], "overwrite")
    assert len(replaced) == 3
    assert history.read(latest.execution_id) == latest
    assert not tuple(bindings.iterate("power", latest.execution_id, "control", Decimal("0.2")))
    deleted = CliRunner().invoke(cli, ["--registry", registry, "delete", "power"], input="y\n")
    assert deleted.exit_code == 0, deleted.output
    with power_sessions.session() as session:
        assert session.scalars(select(PowerExecutionResultORM)).first() is None
