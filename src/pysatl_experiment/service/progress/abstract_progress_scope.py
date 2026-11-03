"""Presentation-independent updates for one bounded area of work."""

from abc import ABC, abstractmethod


class AbstractProgressScope(ABC):
    """Report completed work and separately confirmed durable results."""

    @abstractmethod
    def advance(self, count: int = 1) -> None:
        """Report work accepted by the caller, not merely dispatched to workers."""

    @abstractmethod
    def persisted(self, count: int = 1) -> None:
        """Report represented work only after its transaction commits."""

    @abstractmethod
    def phase(self, description: str) -> None:
        """Describe an operation, including opaque work with no numeric progress."""
