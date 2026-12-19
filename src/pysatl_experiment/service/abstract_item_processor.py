"""Contract for transforming or filtering individual inputs."""

from abc import ABC, abstractmethod
from typing import Generic, TypeVar


InputT = TypeVar("InputT", contravariant=True)
OutputT = TypeVar("OutputT", covariant=True)


class AbstractItemProcessor(Generic[InputT, OutputT], ABC):
    """Transform one item without choosing experiment steps or task order."""

    @abstractmethod
    def process(self, item: InputT) -> OutputT | None:
        """Return an output, or None to filter the item; propagate failures."""
