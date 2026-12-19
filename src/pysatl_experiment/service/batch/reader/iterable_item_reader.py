"""Lazy item reader for iterables, including generators and ranges."""

from collections.abc import Iterable
from typing import TypeVar

from typing_extensions import override

from pysatl_experiment.service.abstract_item_reader import AbstractItemReader


ItemT = TypeVar("ItemT")


class IterableItemReader(AbstractItemReader[ItemT]):
    """Consume the source once without preloading it; None is reserved for EOF."""

    def __init__(self, items: Iterable[ItemT]) -> None:
        self._items = iter(items)

    @override
    def read(self) -> ItemT | None:
        """Return the next item or None after exhaustion."""
        return next(self._items, None)
