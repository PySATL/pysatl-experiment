"""Adapt scope updates to one parent-owned Rich observer."""

from typing import TYPE_CHECKING

from rich.progress import TaskID

from pysatl_experiment.service.progress.abstract_progress_scope import AbstractProgressScope


if TYPE_CHECKING:
    from pysatl_experiment.service.progress.rich_progress_observer import RichProgressObserver


class RichProgressScope(AbstractProgressScope):
    """Keep only an observer and a unique task identity; never send to workers."""

    def __init__(self, observer: "RichProgressObserver", task_id: TaskID) -> None:
        self._observer, self._task_id = observer, task_id

    def advance(self, count: int = 1) -> None:
        """Advance completed work using the observer's synchronized counters."""
        self._observer.update(self._task_id, completed=count)

    def persisted(self, count: int = 1) -> None:
        """Advance the independently confirmed durable count."""
        self._observer.update(self._task_id, persisted=count)

    def phase(self, description: str) -> None:
        """Show a phase immediately without starting a refresh thread."""
        self._observer.update(self._task_id, phase=description)
