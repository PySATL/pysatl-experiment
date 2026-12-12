"""Contracts and adapters for batch readers, processors, and persistence writers."""

from collections.abc import Iterator, Sequence
from unittest.mock import Mock, create_autospec

import numpy as np
import pytest

from pysatl_experiment.persistence import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models import GeneratedSample, GeneratedSampleKey
from pysatl_experiment.service import (
    AbstractBatchObserver,
    AbstractBatchRunner,
    AbstractItemProcessor,
    AbstractItemReader,
    AbstractItemWriter,
)
from pysatl_experiment.service.batch import (
    DbBatchItemWriter,
    IterableItemReader,
    PassThroughItemProcessor,
    SequenceItemReader,
)
from pysatl_experiment.types import Sample


@pytest.mark.parametrize(
    "contract",
    [AbstractItemReader, AbstractItemProcessor, AbstractItemWriter, AbstractBatchObserver, AbstractBatchRunner],
)
def test_contracts_cannot_be_instantiated(contract: type) -> None:
    with pytest.raises(TypeError):
        contract()


def test_sequence_reader_preserves_falsy_items_and_repeated_exhaustion() -> None:
    reader = SequenceItemReader([0, 1])
    assert reader.read() == 0
    assert reader.read() == 1
    assert reader.read() is None
    assert reader.read() is None


def test_iterable_reader_is_lazy_and_preserves_item_identity() -> None:
    consumed: list[int] = []
    item: list[int] = []

    def source() -> Iterator[list[int]]:
        consumed.append(1)
        yield item

    reader = IterableItemReader(source())
    assert consumed == []
    assert reader.read() is item
    assert consumed == [1]
    assert reader.read() is None


def test_pass_through_processor_preserves_item_identity() -> None:
    item = [1, 2]
    assert PassThroughItemProcessor[list[int]]().process(item) is item


def test_db_writer_delegates_to_bound_dao_write_batch() -> None:
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True, spec_set=True)
    sample = GeneratedSample(GeneratedSampleKey("experiment", "series", 2, 0), Sample(np.array([1.0, 2.0])))
    batch = [sample]
    writer = DbBatchItemWriter[GeneratedSample](dao.write_batch)
    writer.write_batch(batch)
    dao.write_batch.assert_called_once_with(batch)
    assert dao.write_batch.call_args.args[0] is batch
    dao.delete.assert_not_called()


def test_db_writer_propagates_failure_without_retry() -> None:
    write = Mock(side_effect=RuntimeError("database unavailable"))
    writer = DbBatchItemWriter[int](write)
    with pytest.raises(RuntimeError, match="database unavailable"):
        writer.write_batch([1, 2])
    write.assert_called_once_with([1, 2])


def test_db_writer_accepts_empty_batches() -> None:
    batches: list[Sequence[int]] = []
    writer = DbBatchItemWriter(batches.append)
    writer.write_batch(())
    assert batches == [()]
