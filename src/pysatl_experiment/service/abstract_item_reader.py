"""Contract for reading batch inputs incrementally."""

from abc import ABC, abstractmethod
from typing import Generic, TypeVar


ItemT = TypeVar("ItemT", covariant=True)


class AbstractItemReader(Generic[ItemT], ABC):
    """Read items without materializing the entire source.

    None is reserved for exhaustion and cannot be an input item. Source
    resource lifetime belongs to the caller; reading failures propagate.
    """

    @abstractmethod
    def read(self) -> ItemT | None:
        """Return the next item, or None when exhausted."""
