"""Cross-process exclusion for one registered experiment identity."""

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from uuid import UUID


class AbstractExperimentLock(ABC):
    """Hold exclusive ownership independently of process identifier namespaces."""

    @abstractmethod
    def acquire(self, name: str, *, timeout: float = 0) -> AbstractContextManager[UUID | None]:
        """Yield a stable lock identity, or None for locks without recovery support."""
