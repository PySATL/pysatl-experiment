"""Bounded read results independent of the storage backend."""

from dataclasses import dataclass
from typing import Generic, TypeVar

from pysatl_experiment.persistence._validation import require_name


ItemT = TypeVar("ItemT", covariant=True)


@dataclass(frozen=True)
class DataBatch(Generic[ItemT]):
    """Return detached items and an opaque cursor, or None when exhausted.

    A cursor is valid only for its original query and read operation on an
    unchanged dataset. An empty batch must be terminal. A nonempty final batch
    may be followed by one empty terminal batch.
    """

    items: tuple[ItemT, ...]
    next_cursor: str | None = None

    def __post_init__(self) -> None:
        """Validate persistence data before it reaches a DAO."""
        if not isinstance(self.items, tuple):
            raise ValueError("items must be a tuple")
        if self.next_cursor is not None:
            require_name(self.next_cursor, "next_cursor")
            if not self.items:
                raise ValueError("An empty batch cannot have a continuation cursor")
