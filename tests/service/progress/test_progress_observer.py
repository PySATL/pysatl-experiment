"""Progress scopes remain isolated, bounded, and safe for concurrent updates."""

from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from unittest.mock import create_autospec, patch

import pytest
from rich.console import Console

from pysatl_experiment.service.progress import AbstractProgressScope, BatchProgressObserver, RichProgressObserver


def test_concurrent_scopes_aggregate_exact_counts_and_release_tasks() -> None:
    output = StringIO()
    observer = RichProgressObserver(console=Console(file=output, width=200), refresh_interval=100)
    with observer.open("Experiment", total=1, unit="tasks") as parent:
        with observer.open("Measurements", total=400, unit="blocks") as scope:

            def complete(_: int) -> None:
                scope.advance()
                scope.persisted()

            with ThreadPoolExecutor(max_workers=4) as workers:
                list(workers.map(complete, range(400)))
            active = observer._progress.tasks
            assert len(active) == 2
            child = active[-1]
            assert child.completed == 400
            assert child.fields["saved"] == 400
            assert active[0].completed == 0
        assert len(observer._progress.tasks) == 1
        parent.advance()
    assert observer._progress.tasks == []
    assert "1/1 tasks" in output.getvalue()


def test_failure_and_cancellation_release_display_and_allow_reuse() -> None:
    output = StringIO()
    observer = RichProgressObserver(console=Console(file=output, width=200))
    with pytest.raises(RuntimeError, match="failed write"):
        with observer.open("Save", total=3) as scope:
            scope.advance(2)
            raise RuntimeError("failed write")
    assert "Failed" in output.getvalue()
    with pytest.raises(KeyboardInterrupt):
        with observer.open("Cancelled"):
            raise KeyboardInterrupt
    assert "Cancelled" in output.getvalue()
    with observer.open("Next", total=1) as scope:
        scope.advance()
    assert "Done" in output.getvalue()
    assert observer._progress.tasks == []


def test_refresh_is_throttled_without_a_background_thread() -> None:
    observer = RichProgressObserver(console=Console(file=StringIO()), refresh_interval=10)
    with observer.open("Work", total=100) as scope:
        with patch.object(observer._progress, "refresh") as refresh:
            for _ in range(100):
                scope.advance()
            refresh.assert_not_called()
            scope.phase("Saving")
            refresh.assert_called_once()
        assert observer._progress.live._refresh_thread is None


def test_batch_writer_notifications_do_not_claim_durability() -> None:
    scope = create_autospec(AbstractProgressScope, instance=True)
    batch = BatchProgressObserver(scope)
    batch.processed(3)
    batch.written(3)
    batch.filtered(1)
    scope.advance.assert_called_once_with(3)
    scope.persisted.assert_not_called()


def test_invalid_counts_do_not_change_progress() -> None:
    observer = RichProgressObserver(console=Console(file=StringIO()))
    with observer.open("Work", total=1) as scope:
        with pytest.raises(ValueError, match="nonnegative"):
            scope.advance(-1)
        assert observer._progress.tasks[0].completed == 0


def test_terminal_shows_completed_and_saved_counts_at_standard_width(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TERM", "xterm-256color")
    output = StringIO()
    observer = RichProgressObserver(console=Console(file=output, width=80, force_terminal=True, color_system=None))
    with observer.open("Experiment", total=9, unit="tasks"):
        with observer.open("Measurements", total=2100, unit="blocks") as scope:
            scope.advance(1240)
            scope.persisted(1200)
            scope.phase("Measuring")
    assert "1240/2100 blocks · saved 1200" in output.getvalue()
    assert "Measuring" in output.getvalue()


def test_closed_scope_rejects_late_notifications() -> None:
    observer = RichProgressObserver(console=Console(file=StringIO()))
    with observer.open("Work") as scope:
        scope.advance()
    with pytest.raises(RuntimeError, match="closed"):
        scope.advance()
