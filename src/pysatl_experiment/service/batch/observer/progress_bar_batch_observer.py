"""Rich progress display for batch processing and persistence."""

from types import TracebackType

from rich.console import Console
from rich.progress import BarColumn, Progress, TaskProgressColumn, TextColumn, TimeElapsedColumn
from typing_extensions import override

from pysatl_experiment.service.abstract_batch_observer import AbstractBatchObserver


class ProgressBarBatchObserver(AbstractBatchObserver):
    """Display processed inputs and separate written and filtered item counts.

    Use as a context manager around the entire batch run. Unknown totals show
    a running count without a percentage. Completion means processing finished;
    the final success status is shown only on normal context exit, after writing.
    Output counts do not expand collection results or imply transaction commit.
    """

    def __init__(
        self,
        total: int | None = None,
        description: str = "Processing",
        *,
        console: Console | None = None,
    ) -> None:
        if total is not None and (isinstance(total, bool) or not isinstance(total, int) or total < 0):
            raise ValueError("total must be a nonnegative integer or None")
        self.processed_count = 0
        self.filtered_count = 0
        self.written_count = 0
        self._progress = Progress(
            TextColumn("{task.description}", markup=False),
            BarColumn(),
            TaskProgressColumn(),
            TextColumn("{task.completed:.0f}" + (f"/{total}" if total is not None else "")),
            TextColumn("Written: {task.fields[written]} · Filtered: {task.fields[filtered]}"),
            TimeElapsedColumn(),
            TextColumn("{task.fields[status]}", markup=False),
            console=console if console is not None else Console(stderr=True),
        )
        self._task_id = self._progress.add_task(description, total=total, start=False, written=0, filtered=0, status="")

    def __enter__(self) -> "ProgressBarBatchObserver":
        """Start displaying progress and measuring elapsed time."""
        self._progress.start_task(self._task_id)
        self._progress.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Keep final counters visible and propagate any execution error."""
        try:
            self._progress.update(self._task_id, status="Done" if exc_type is None else "Failed")
            self._progress.stop_task(self._task_id)
        finally:
            self._progress.stop()

    @override
    def processed(self, count: int) -> None:
        """Advance the bar for successfully processed or directly read inputs."""
        self.processed_count += count
        self._progress.update(self._task_id, advance=count)

    @override
    def filtered(self, count: int) -> None:
        """Increment the count of inputs excluded by processing."""
        self.filtered_count += count
        self._progress.update(self._task_id, filtered=self.filtered_count)

    @override
    def written(self, count: int) -> None:
        """Increment the output count after a successful write."""
        self.written_count += count
        self._progress.update(self._task_id, written=self.written_count)
