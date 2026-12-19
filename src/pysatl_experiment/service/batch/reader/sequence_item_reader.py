"""Item reader for existing in-memory sequences."""

from collections.abc import Sequence
from typing import TypeVar

from typing_extensions import override

from pysatl_experiment.service.batch.reader.iterable_item_reader import IterableItemReader


ItemT = TypeVar("ItemT")


class SequenceItemReader(IterableItemReader[ItemT]):
    """Read a sequence in order without copying its items."""

    @override
    def __init__(self, items: Sequence[ItemT]) -> None:
        super().__init__(items)
