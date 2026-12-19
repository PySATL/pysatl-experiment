"""Identity processor for batch inputs."""

from typing import TypeVar

from typing_extensions import override

from pysatl_experiment.service.abstract_item_processor import AbstractItemProcessor


ItemT = TypeVar("ItemT")


class PassThroughItemProcessor(AbstractItemProcessor[ItemT, ItemT]):
    """Return the supplied item without modification or copying."""

    @override
    def process(self, item: ItemT) -> ItemT:
        """Return the same item."""
        return item
