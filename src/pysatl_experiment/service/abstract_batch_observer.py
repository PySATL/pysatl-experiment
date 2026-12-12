"""Presentation-independent notifications about batch processing."""

from abc import ABC, abstractmethod


class AbstractBatchObserver(ABC):
    """Receive item counts in the calling process and thread.

    Collection outputs count as individual items and are not flattened.
    Observer failures propagate and stop the run. Display lifecycle belongs
    to the caller; written confirms writer success, not a universal DB commit.
    """

    @abstractmethod
    def processed(self, count: int) -> None:
        """Report successful inputs, including items filtered by processing."""

    @abstractmethod
    def filtered(self, count: int) -> None:
        """Report inputs whose processor returned None."""

    @abstractmethod
    def written(self, count: int) -> None:
        """Report outputs only after their writer returned successfully."""
