"""Observe scoped work without depending on presentation or worker backends."""

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager

from pysatl_experiment.service.progress.abstract_progress_scope import AbstractProgressScope


class AbstractProgressObserver(ABC):
    """Own isolated scopes shared by components within one execution.

    Implementations must accept concurrent caller-thread notifications. Workers
    normally return results through existing transports; observers stay in the
    parent process. Context exit reports success, failure, or cancellation.
    """

    @abstractmethod
    def open(
        self, description: str, *, total: int | None = None, unit: str = "items"
    ) -> AbstractContextManager[AbstractProgressScope]:
        """Open a scope whose counters refer to one explicit unit of work."""
