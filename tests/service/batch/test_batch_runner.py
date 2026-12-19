"""Batch boundaries, worker ownership, observer events, and failure recovery."""

import os
from collections.abc import Iterator, Sequence
from threading import Lock, get_ident
from typing import Literal, TypeVar, cast

import pytest
from typing_extensions import override

from pysatl_experiment.parallel import Scheduler, no_context
from pysatl_experiment.service import (
    AbstractBatchObserver,
    AbstractItemProcessor,
    AbstractItemReader,
    AbstractItemWriter,
)
from pysatl_experiment.service.batch import (
    BatchRunner,
    IterableItemReader,
    PassThroughItemProcessor,
    SequenceItemReader,
)


ItemT = TypeVar("ItemT")
Backend = Literal["thread", "process"]


class RecordingWriter(AbstractItemWriter[ItemT]):
    def __init__(self) -> None:
        self.batches: list[list[ItemT]] = []
        self.owner = os.getpid(), get_ident()
        self.lock = Lock()

    @override
    def write_batch(self, items: Sequence[ItemT]) -> None:
        assert (os.getpid(), get_ident()) == self.owner
        self.batches.append(list(items))


class RecordingObserver(AbstractBatchObserver):
    def __init__(self) -> None:
        self.events: list[tuple[str, int]] = []
        self.owner = os.getpid(), get_ident()
        self.lock = Lock()

    def _record(self, event: str, count: int) -> None:
        assert (os.getpid(), get_ident()) == self.owner
        self.events.append((event, count))

    @override
    def processed(self, count: int) -> None:
        self._record("processed", count)

    @override
    def filtered(self, count: int) -> None:
        self._record("filtered", count)

    @override
    def written(self, count: int) -> None:
        self._record("written", count)


class FilterAndIdentify(AbstractItemProcessor[int, tuple[str, int, int]]):
    @override
    def process(self, item: int) -> tuple[str, int, int] | None:
        if item % 2:
            return None
        return str(item), os.getpid(), get_ident()


class FailOnThird(AbstractItemProcessor[int, int]):
    @override
    def process(self, item: int) -> int:
        if item == 3:
            raise ValueError("processing failed")
        return item


class FailingReader(AbstractItemReader[int]):
    def __init__(self) -> None:
        self.calls = 0

    @override
    def read(self) -> int:
        if self.calls == 3:
            raise ValueError("reading failed")
        self.calls += 1
        return self.calls


@pytest.fixture(params=["sequential", "thread", "process"])
def runner(request: pytest.FixtureRequest) -> Iterator[BatchRunner]:
    if request.param == "sequential":
        yield BatchRunner(write_batch_size=2)
    else:
        with Scheduler(1, no_context, backend=cast(Backend, request.param), max_pending=1) as scheduler:
            yield BatchRunner(scheduler, write_batch_size=2)


def test_filtering_and_bounded_writes(runner: BatchRunner) -> None:
    writer = RecordingWriter[tuple[str, int, int]]()
    observer = RecordingObserver()
    runner.run(SequenceItemReader(range(9)), writer, processor=FilterAndIdentify(), observer=observer)
    assert [len(batch) for batch in writer.batches] == [2, 2, 1]
    assert sorted(item[0] for batch in writer.batches for item in batch) == ["0", "2", "4", "6", "8"]
    assert observer.events.count(("processed", 1)) == 9
    assert observer.events.count(("filtered", 1)) == 4
    assert [count for event, count in observer.events if event == "written"] == [2, 2, 1]


@pytest.mark.parametrize("backend", ["thread", "process"])
def test_parallel_processor_runs_in_worker_but_writing_and_observing_stay_local(backend: Backend) -> None:
    writer = RecordingWriter[tuple[str, int, int]]()
    observer = RecordingObserver()
    with Scheduler(2, no_context, backend=backend) as scheduler:
        BatchRunner(scheduler, write_batch_size=2).run(
            SequenceItemReader(range(4)), writer, processor=FilterAndIdentify(), observer=observer
        )
    outputs = [item for batch in writer.batches for item in batch]
    assert len(outputs) == 2
    assert all((pid, thread) != writer.owner for _, pid, thread in outputs)
    if backend == "process":
        assert all(pid != os.getpid() for _, pid, _ in outputs)


def test_without_processor_does_not_use_scheduler() -> None:
    writer = RecordingWriter[int]()
    scheduler = Scheduler(1, no_context)
    BatchRunner(scheduler, write_batch_size=2).run(SequenceItemReader([0, 1, 2]), writer)
    assert writer.batches == [[0, 1], [2]]


def test_sequential_processor_can_use_nonpicklable_state() -> None:
    class LocalProcessor(AbstractItemProcessor[int, int]):
        def __init__(self) -> None:
            self.lock = Lock()

        @override
        def process(self, item: int) -> int:
            assert (os.getpid(), get_ident()) == writer.owner
            return item * 2

    writer = RecordingWriter[int]()
    BatchRunner(write_batch_size=2).run(SequenceItemReader(range(3)), writer, processor=LocalProcessor())
    assert writer.batches == [[0, 2], [4]]


def test_collection_results_are_not_flattened(runner: BatchRunner) -> None:
    writer = RecordingWriter[list[int]]()
    runner.run(SequenceItemReader([[1, 2], [3], [4, 5]]), writer, processor=PassThroughItemProcessor[list[int]]())
    assert writer.batches == [[[1, 2], [3]], [[4, 5]]]


def test_processing_failure_preserves_writes_without_flushing_remainder(runner: BatchRunner) -> None:
    writer = RecordingWriter[int]()
    observer = RecordingObserver()
    with pytest.raises(ValueError, match="processing failed"):
        runner.run(SequenceItemReader(range(5)), writer, processor=FailOnThird(), observer=observer)
    assert writer.batches == [[0, 1]]
    assert observer.events.count(("processed", 1)) == 3
    assert [count for event, count in observer.events if event == "written"] == [2]


def test_read_failure_does_not_flush_pending_output(runner: BatchRunner) -> None:
    writer = RecordingWriter[int]()
    with pytest.raises(ValueError, match="reading failed"):
        runner.run(FailingReader(), writer, processor=PassThroughItemProcessor[int]())
    assert writer.batches == [[1, 2]]


def test_write_failure_is_not_retried_and_runner_can_be_reused(runner: BatchRunner) -> None:
    class FailingWriter(RecordingWriter[int]):
        @override
        def write_batch(self, items: Sequence[int]) -> None:
            attempts.append(list(items))
            if len(attempts) == 2:
                raise ValueError("writing failed")
            super().write_batch(items)

    attempts: list[list[int]] = []
    writer = FailingWriter()
    observer = RecordingObserver()
    reader = SequenceItemReader(range(5))
    with pytest.raises(ValueError, match="writing failed"):
        runner.run(reader, writer, processor=PassThroughItemProcessor[int](), observer=observer)
    assert attempts == [[0, 1], [2, 3]]
    assert writer.batches == [[0, 1]]
    assert [count for event, count in observer.events if event == "written"] == [2]
    assert reader.read() == 4
    recovered = RecordingWriter[int]()
    runner.run(SequenceItemReader([7]), recovered, processor=PassThroughItemProcessor[int]())
    assert recovered.batches == [[7]]


def test_observer_failure_stops_run_without_flushing(runner: BatchRunner) -> None:
    class FailingObserver(RecordingObserver):
        @override
        def processed(self, count: int) -> None:
            raise RuntimeError("observer failed")

    reader = SequenceItemReader([1, 2])
    writer = RecordingWriter[int]()
    with pytest.raises(RuntimeError, match="observer failed"):
        runner.run(reader, writer, processor=PassThroughItemProcessor[int](), observer=FailingObserver())
    assert writer.batches == []
    assert reader.read() == 2


def test_direct_observer_events_follow_read_and_successful_write() -> None:
    observer = RecordingObserver()

    class ObservedWriter(RecordingWriter[int]):
        @override
        def write_batch(self, items: Sequence[int]) -> None:
            observer.events.append(("write", len(items)))
            super().write_batch(items)

    BatchRunner(write_batch_size=2).run(SequenceItemReader([0, 1, 2]), ObservedWriter(), observer=observer)
    assert observer.events == [
        ("processed", 1),
        ("processed", 1),
        ("write", 2),
        ("written", 2),
        ("processed", 1),
        ("write", 1),
        ("written", 1),
    ]


def test_generator_input_is_read_incrementally() -> None:
    writer = RecordingWriter[int]()

    def items() -> Iterator[int]:
        yield 0
        yield 1
        assert writer.batches == [[0, 1]]
        yield 2

    BatchRunner(write_batch_size=2).run(IterableItemReader(items()), writer)
    assert writer.batches == [[0, 1], [2]]


def test_write_notification_failure_does_not_repeat_a_successful_write() -> None:
    class FailingObserver(RecordingObserver):
        @override
        def written(self, count: int) -> None:
            raise RuntimeError("notification failed")

    writer = RecordingWriter[int]()
    with pytest.raises(RuntimeError, match="notification failed"):
        BatchRunner(write_batch_size=2).run(SequenceItemReader(range(3)), writer, observer=FailingObserver())
    assert writer.batches == [[0, 1]]


def test_unstarted_scheduler_is_rejected_before_reading_input() -> None:
    reader = SequenceItemReader([1, 2])
    runner = BatchRunner(Scheduler(1, no_context))
    with pytest.raises(RuntimeError, match="not started"):
        runner.run(reader, RecordingWriter[int](), processor=PassThroughItemProcessor[int]())
    assert reader.read() == 1


def test_empty_input_emits_no_events(runner: BatchRunner) -> None:
    observer = RecordingObserver()
    writer = RecordingWriter[int]()
    runner.run(SequenceItemReader[int]([]), writer, processor=PassThroughItemProcessor[int](), observer=observer)
    assert writer.batches == [] and observer.events == []


def test_all_filtered_inputs_produce_no_writes(runner: BatchRunner) -> None:
    observer = RecordingObserver()
    writer = RecordingWriter[tuple[str, int, int]]()
    runner.run(SequenceItemReader([1, 3, 5]), writer, processor=FilterAndIdentify(), observer=observer)
    assert writer.batches == []
    assert observer.events.count(("processed", 1)) == 3
    assert observer.events.count(("filtered", 1)) == 3
    assert not any(event == "written" for event, _ in observer.events)


@pytest.mark.parametrize("size", [0, -1, True, 1.5])
def test_invalid_batch_sizes_are_rejected(size: int | float) -> None:
    with pytest.raises(ValueError, match="write_batch_size"):
        BatchRunner(write_batch_size=cast(int, size))


def test_default_observer_lifecycle_and_explicit_override() -> None:
    from contextlib import contextmanager

    default = RecordingObserver()
    events: list[str] = []

    @contextmanager
    def observe() -> Iterator[RecordingObserver]:
        events.append("entered")
        try:
            yield default
        finally:
            events.append("exited")

    runner = BatchRunner(write_batch_size=2, observer_factory=observe)
    writer: RecordingWriter[int] = RecordingWriter()
    runner.run(SequenceItemReader([1, 2, 3]), writer)
    assert events == ["entered", "exited"]
    assert default.events == [("processed", 1), ("processed", 1), ("written", 2), ("processed", 1), ("written", 1)]
    explicit = RecordingObserver()
    runner.run(SequenceItemReader([4]), writer, observer=explicit)
    assert events == ["entered", "exited"]
    assert explicit.events == [("processed", 1), ("written", 1)]


@pytest.mark.parametrize("workers", [1, 2])
@pytest.mark.parametrize("threshold", [0.2, 0.25])
def test_isolation_counts_streamed_inputs(workers: int, threshold: float) -> None:
    from pysatl_experiment.factory.batch.batch_runner_factory import BatchRunnerFactory
    from pysatl_experiment.parallel import TaskFailuresExceededError
    from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy

    writer: RecordingWriter[int] = RecordingWriter()
    reader = IterableItemReader(iter([1, 2, 3, 4]))
    with BatchRunnerFactory(backend="thread").create(
        write_batch_size=1,
        parallel_workers=workers,
        failure_policy=TaskFailurePolicy.ISOLATE,
        failure_threshold=threshold,
    ) as batch:
        if threshold < 0.25:
            with pytest.raises(TaskFailuresExceededError, match="1 of 4"):
                batch.run(reader, writer, processor=FailOnThird())
        else:
            batch.run(reader, writer, processor=FailOnThird())
    assert sorted(writer.batches) == [[1], [2], [4]]
