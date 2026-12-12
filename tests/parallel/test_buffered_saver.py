"""Behavioral tests for incremental, bounded batch saving."""

from collections.abc import Iterator
from typing import cast
from unittest.mock import Mock

import pytest

from pysatl_experiment.parallel import BufferedSaver


@pytest.mark.parametrize("buffer_size", [1, 2, 10, 100])
def test_extend_preserves_order_and_bounds_batches(buffer_size: int) -> None:
    batches: list[list[int]] = []
    saver = BufferedSaver(batches.append, buffer_size=buffer_size)
    source = range(buffer_size * 2 + 1)

    saver.extend(iter(source))

    assert len(batches) == len(source) // buffer_size
    assert all(len(batch) == buffer_size for batch in batches)
    assert [item for batch in batches for item in batch] == list(source[: len(batches) * buffer_size])
    saver.flush()
    assert batches[-1] == [buffer_size * 2]
    assert [item for batch in batches for item in batch] == list(source)
    assert all(len(batch) <= buffer_size for batch in batches)


def test_add_saves_only_when_full_and_flush_saves_remainder() -> None:
    batches: list[list[str]] = []
    saver = BufferedSaver(batches.append, buffer_size=2)
    saver.add("first")
    assert batches == []
    saver.add("second")
    assert batches == [["first", "second"]]
    saver.add("third")
    saver.flush()
    assert batches == [["first", "second"], ["third"]]


def test_default_capacity_is_ten() -> None:
    batches: list[list[int]] = []
    saver = BufferedSaver(batches.append)
    saver.extend(range(9))
    assert batches == []
    saver.add(9)
    assert batches == [list(range(10))]


def test_empty_and_repeated_flush_do_not_duplicate_writes() -> None:
    save = Mock()
    saver: BufferedSaver[int] = BufferedSaver(save, buffer_size=2)
    saver.extend(iter(()))
    saver.flush()
    save.assert_not_called()
    saver.add(1)
    saver.flush()
    saver.flush()
    save.assert_called_once_with([1])


@pytest.mark.parametrize("buffer_size", [0, -1, True, False, 1.5, "2", None])
def test_invalid_capacity_is_rejected_without_writing(buffer_size: int | float | str | None) -> None:
    save = Mock()
    with pytest.raises(ValueError, match="buffer_size"):
        BufferedSaver(save, buffer_size=cast(int, buffer_size))
    save.assert_not_called()


def test_failed_automatic_flush_retains_batch_for_explicit_retry() -> None:
    save = Mock(side_effect=[RuntimeError("write failed"), None])
    saver: BufferedSaver[str] = BufferedSaver(save, buffer_size=2)
    saver.add("first")

    with pytest.raises(RuntimeError, match="write failed"):
        saver.add("second")

    assert save.call_count == 1
    saver.flush()
    assert save.call_count == 2
    assert [call.args[0] for call in save.call_args_list] == [["first", "second"], ["first", "second"]]
    saver.flush()
    assert save.call_count == 2


def test_saver_passes_independent_lists_to_writer() -> None:
    batches: list[list[int]] = []
    saver = BufferedSaver(batches.append, buffer_size=2)
    saver.extend(range(4))
    assert batches == [[0, 1], [2, 3]]
    batches[0].append(99)
    saver.add(4)
    saver.flush()
    assert batches[1:] == [[2, 3], [4]]


def test_extend_consumes_source_incrementally() -> None:
    batches: list[list[int]] = []
    saver = BufferedSaver(batches.append, buffer_size=2)

    def source() -> Iterator[int]:
        yield 0
        yield 1
        assert batches == [[0, 1]]
        yield 2

    saver.extend(source())
    saver.flush()
    assert batches == [[0, 1], [2]]


def test_input_failure_preserves_committed_batches_and_pending_remainder() -> None:
    batches: list[list[int]] = []
    saver = BufferedSaver(batches.append, buffer_size=2)

    def source() -> Iterator[int]:
        yield from range(3)
        raise ValueError("source failed")

    with pytest.raises(ValueError, match="source failed"):
        saver.extend(source())
    assert batches == [[0, 1]]
    saver.flush()
    assert batches == [[0, 1], [2]]


def test_write_failure_stops_consuming_source() -> None:
    consumed: list[int] = []
    save = Mock(side_effect=RuntimeError("write failed"))
    saver: BufferedSaver[int] = BufferedSaver(save, buffer_size=2)

    def source() -> Iterator[int]:
        for value in range(10):
            consumed.append(value)
            yield value

    with pytest.raises(RuntimeError, match="write failed"):
        saver.extend(source())
    assert consumed == [0, 1]
    save.assert_called_once_with([0, 1])
