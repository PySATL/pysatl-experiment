"""Prepared work remains repeatable without temporary plan files."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pysatl_experiment.service.planning import ExperimentPlanBuilder
from pysatl_experiment.types.planning import ExperimentPlanItem, PowerDeletionTask


def test_large_snapshot_is_repeatable_without_temporary_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))

    def items() -> Iterator[ExperimentPlanItem]:
        for index in range(100_000):
            yield ExperimentPlanItem("delete", PowerDeletionTask(f"experiment-{index}"))

    with ExperimentPlanBuilder() as builder:
        builder.extend(items())
        plan = builder.build()
    with plan:
        assert len(plan.items) == 100_000
        assert plan.items[0].task == PowerDeletionTask("experiment-0")
        assert plan.items[-1].task == PowerDeletionTask("experiment-99999")
        assert sum(1 for _ in plan.items) == sum(1 for _ in plan.items) == 100_000
        assert list(tmp_path.iterdir()) == []
    assert list(tmp_path.iterdir()) == []


def test_failed_planning_removes_partial_task_snapshots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))

    def incomplete() -> Iterator[ExperimentPlanItem]:
        yield ExperimentPlanItem("delete", PowerDeletionTask("first"))
        raise RuntimeError("checkpoint read failed")

    with pytest.raises(RuntimeError, match="checkpoint read failed"), ExperimentPlanBuilder() as builder:
        builder.extend(incomplete())
    assert list(tmp_path.iterdir()) == []


def test_many_snapshots_preserve_independent_contents_without_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    with ExperimentPlanBuilder() as builder:
        for _ in range(200):
            assert builder.snapshot(()) == ()
        assert list(tmp_path.iterdir()) == []
        snapshots = [builder.snapshot((index, index + 1)) for index in range(300)]
        assert list(tmp_path.iterdir()) == []
        plan = builder.build()
    with plan:
        for index, snapshot in enumerate(snapshots):
            assert tuple(snapshot) == (index, index + 1)
            assert snapshot[-1] == index + 1
    assert list(tmp_path.iterdir()) == []
