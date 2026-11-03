"""Adapt a DAO batch-write method to the item writer contract."""

from collections.abc import Callable, Sequence
from typing import TypeVar

from typing_extensions import override

from pysatl_experiment.service.abstract_item_writer import AbstractItemWriter


ItemT = TypeVar("ItemT")


class DbBatchItemWriter(AbstractItemWriter[ItemT]):
    """Delegate each bounded batch to an injected DAO.write_batch method.

    The DAO owns transaction boundaries. This adapter does not create a session,
    buffer another batch, retry writes, or depend on a particular entity or DBMS.
    """

    def __init__(self, write_batch: Callable[[Sequence[ItemT]], None]) -> None:
        self._write_batch = write_batch

    @override
    def write_batch(self, items: Sequence[ItemT]) -> None:
        """Pass the batch directly to persistence and propagate any failure."""
        self._write_batch(items)
