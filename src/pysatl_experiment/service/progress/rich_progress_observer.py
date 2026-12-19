"""Thread-safe parent-process progress with throttled synchronous rendering."""

from collections.abc import Iterator
from contextlib import contextmanager
from threading import RLock
from time import monotonic

from rich.console import Console
from rich.progress import BarColumn, Progress, TaskID, TextColumn, TimeElapsedColumn
from rich.table import Column
from typing_extensions import override

from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.abstract_progress_scope import AbstractProgressScope
from pysatl_experiment.service.progress.rich_progress_scope import RichProgressScope


class RichProgressObserver(AbstractProgressObserver):
    """Display scoped completed and saved work on stderr without a refresh thread.

    Active tasks are bounded by concurrently open scopes; completed child tasks
    are removed. Notifications are aggregated under a lock, with at most one
    periodic refresh per interval. Scope and phase transitions refresh directly.
    """

    def __init__(self, *, console: Console | None = None, refresh_interval: float = 0.1) -> None:
        if refresh_interval <= 0:
            raise ValueError("refresh_interval must be positive")
        self._progress = Progress(
            TextColumn("{task.description}", markup=False, table_column=Column(max_width=24, no_wrap=True)),
            BarColumn(),
            TextColumn("{task.fields[counter]}", markup=False, table_column=Column(no_wrap=True)),
            TimeElapsedColumn(table_column=Column(min_width=7, no_wrap=True)),
            TextColumn("{task.fields[phase]}", markup=False, table_column=Column(max_width=16, no_wrap=True)),
            TextColumn("{task.fields[status]}", markup=False),
            console=console if console is not None else Console(stderr=True),
            auto_refresh=False,
        )
        self._lock = RLock()
        self._active: set[TaskID] = set()
        self._last_refresh = 0.0
        self._interval = refresh_interval

    @override
    @contextmanager
    def open(
        self, description: str, *, total: int | None = None, unit: str = "items"
    ) -> Iterator[AbstractProgressScope]:
        """Finalize a scope on every exit and release its display resources."""
        if total is not None and (isinstance(total, bool) or not isinstance(total, int) or total < 0):
            raise ValueError("total must be a nonnegative integer or None")
        with self._lock:
            root = not self._active
            task_id = self._progress.add_task(
                description,
                total=total,
                unit=unit,
                saved=0,
                phase="",
                status="",
                counter=f"0/{total} {unit}" if total is not None else "",
            )
            self._active.add(task_id)
            self.update(task_id)
            if root:
                self._progress.start()
        status = "Done" if total != 0 else "No work"
        try:
            yield RichProgressScope(self, task_id)
        except BaseException as error:
            status = "Failed" if isinstance(error, Exception) else "Cancelled"
            raise
        finally:
            with self._lock:
                self._progress.update(task_id, status=status)
                self._progress.stop_task(task_id)
                self._progress.refresh()
                self._active.remove(task_id)
                if not self._active:
                    self._progress.stop()
                self._progress.remove_task(task_id)

    def update(self, task_id: TaskID, *, completed: int = 0, persisted: int = 0, phase: str | None = None) -> None:
        """Aggregate counts without rendering on every completed input."""
        if completed < 0 or persisted < 0:
            raise ValueError("progress increments must be nonnegative")
        with self._lock:
            task = next((item for item in self._progress.tasks if item.id == task_id), None)
            if task is None:
                raise RuntimeError("Progress scope is closed")
            saved = task.fields["saved"] + persisted
            done = task.completed + completed
            counter = f"{done:.0f}" + (f"/{task.total:.0f}" if task.total is not None else "")
            counter += f" {task.fields['unit']}"
            if task.total is None and not done:
                counter = ""
            if saved:
                counter += f" · saved {saved}"
            self._progress.update(
                task_id,
                advance=completed,
                saved=saved,
                counter=counter,
                phase=phase if phase is not None else task.fields["phase"],
            )
            now = monotonic()
            if phase is not None or now - self._last_refresh >= self._interval:
                self._progress.refresh()
                self._last_refresh = now
