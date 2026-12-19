"""Contract for writing caller-bounded output batches."""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import Generic, TypeVar


ItemT = TypeVar("ItemT", contravariant=True)


class AbstractItemWriter(Generic[ItemT], ABC):
    """Write a batch synchronously, owning or delegating its persistence boundary.

    DAO adapters let the DAO manage sessions and transactions. The batch runner
    never opens a transaction or retries a failed write implicitly.
    """

    @abstractmethod
    def write_batch(self, items: Sequence[ItemT]) -> None:
        """Write the supplied batch, possibly empty, and propagate failures."""
