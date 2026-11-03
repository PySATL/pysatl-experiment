"""Cross-process exclusion for one registered experiment identity."""

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager


class AbstractExperimentLock(ABC):
    """Hold exclusive ownership independently of process identifier namespaces."""

    @abstractmethod
    def acquire(self, name: str, *, timeout: float = 0) -> AbstractContextManager[None]:
        """Acquire immediately or reject a concurrent owner."""
