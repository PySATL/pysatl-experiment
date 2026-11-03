"""Replaceable execution of an item processing chain within an experiment step."""

from abc import ABC, abstractmethod
from typing import TypeVar, overload

from pysatl_experiment.service.abstract_batch_observer import AbstractBatchObserver
from pysatl_experiment.service.abstract_item_processor import AbstractItemProcessor
from pysatl_experiment.service.abstract_item_reader import AbstractItemReader
from pysatl_experiment.service.abstract_item_writer import AbstractItemWriter


InputT = TypeVar("InputT")
OutputT = TypeVar("OutputT")


class AbstractBatchRunner(ABC):
    """Process one prepared source without selecting or invoking experiment steps."""

    @overload
    def run(
        self,
        reader: AbstractItemReader[InputT],
        writer: AbstractItemWriter[OutputT],
        *,
        processor: AbstractItemProcessor[InputT, OutputT],
        observer: AbstractBatchObserver | None = None,
    ) -> None: ...

    @overload
    def run(
        self,
        reader: AbstractItemReader[InputT],
        writer: AbstractItemWriter[InputT],
        *,
        processor: None = None,
        observer: AbstractBatchObserver | None = None,
    ) -> None: ...

    @abstractmethod
    def run(
        self,
        reader: AbstractItemReader[InputT],
        writer: AbstractItemWriter[OutputT],
        *,
        processor: AbstractItemProcessor[InputT, OutputT] | None = None,
        observer: AbstractBatchObserver | None = None,
    ) -> None:
        """Write bounded batches; on failure preserve prior writes and discard the remainder."""
