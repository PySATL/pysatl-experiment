"""Sequential or scheduled processing with bounded output buffering."""

from collections.abc import Callable, Generator, Iterator
from contextlib import AbstractContextManager, closing
from functools import partial
from typing import TypeVar, cast, overload

from typing_extensions import override

from pysatl_experiment.parallel.buffered_saver import BufferedSaver
from pysatl_experiment.parallel.scheduler import Scheduler
from pysatl_experiment.parallel.task_outcomes import TaskOutcomes
from pysatl_experiment.service.abstract_batch_observer import AbstractBatchObserver
from pysatl_experiment.service.abstract_batch_runner import AbstractBatchRunner
from pysatl_experiment.service.abstract_item_processor import AbstractItemProcessor
from pysatl_experiment.service.abstract_item_reader import AbstractItemReader
from pysatl_experiment.service.abstract_item_writer import AbstractItemWriter
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


InputT = TypeVar("InputT")
OutputT = TypeVar("OutputT")


def _read_items(reader: AbstractItemReader[InputT]) -> Iterator[InputT]:
    while (item := reader.read()) is not None:
        yield item


def _process_item(processor: AbstractItemProcessor[InputT, OutputT], item: InputT, context: None) -> OutputT | None:
    return processor.process(item)


class BatchRunner(AbstractBatchRunner):
    """Read and write locally; optionally process using a caller-owned scheduler.

    Without a scheduler, processing is sequential in the caller. A supplied
    scheduler must already be started; without a processor it is unused.
    Process workers require picklable processors, inputs, and outputs. Readers,
    writers, and observers stay in the caller. Scheduled outputs arrive in
    completion order. This runner does not create benchmark process sessions.

    Full output batches are written as they fill; the remainder is written
    only on normal completion. Errors propagate without flushing the unfinished
    batch or retrying writes. Completed writes are not rolled back. Input
    read-ahead is bounded by the scheduler; collection results are not flattened.

    An optional observer factory scopes a default observer around processing and
    the final flush. Explicit observers take precedence and retain caller-owned
    lifecycle management. Observer contexts remain in the calling process.
    """

    def __init__(
        self,
        scheduler: Scheduler[None] | None = None,
        write_batch_size: int = 1000,
        *,
        failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST,
        failure_threshold: float = 0.01,
        observer_factory: Callable[[], AbstractContextManager[AbstractBatchObserver]] | None = None,
    ) -> None:
        if isinstance(write_batch_size, bool) or not isinstance(write_batch_size, int) or write_batch_size <= 0:
            raise ValueError("write_batch_size must be a positive integer")
        self._observer_factory = observer_factory
        self._scheduler = scheduler
        if not 0 <= failure_threshold <= 1:
            raise ValueError("failure_threshold must be in the [0, 1] range.")
        self._failure_policy = failure_policy
        self._failure_threshold = failure_threshold
        self._write_batch_size = write_batch_size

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

    @override
    def run(
        self,
        reader: AbstractItemReader[InputT],
        writer: AbstractItemWriter[OutputT],
        *,
        processor: AbstractItemProcessor[InputT, OutputT] | None = None,
        observer: AbstractBatchObserver | None = None,
    ) -> None:
        """Write full batches and the final remainder, filtering None results."""
        if observer is None and self._observer_factory is not None:
            with self._observer_factory() as progress:
                self._run(reader, writer, processor, progress)
            return

        self._run(reader, writer, processor, observer)

    def _run(
        self,
        reader: AbstractItemReader[InputT],
        writer: AbstractItemWriter[OutputT],
        processor: AbstractItemProcessor[InputT, OutputT] | None,
        observer: AbstractBatchObserver | None,
    ) -> None:
        def write_batch(items: list[OutputT]) -> None:
            writer.write_batch(items)
            if observer is not None:
                observer.written(len(items))

        saver = BufferedSaver(save_func=write_batch, buffer_size=self._write_batch_size)
        with closing(self._process_items(reader, processor)) as results:
            for result in results:
                if observer is not None:
                    observer.processed(1)
                if result is not None:
                    saver.add(result)
                elif observer is not None:
                    observer.filtered(1)
        saver.flush()

    def _process_items(
        self, reader: AbstractItemReader[InputT], processor: AbstractItemProcessor[InputT, OutputT] | None
    ) -> Generator[OutputT | None, None, None]:
        if processor is None:
            # The overload without a processor requires matching input/output types.
            yield from cast(Iterator[OutputT], _read_items(reader))
        elif self._scheduler is None:
            outcomes = TaskOutcomes()
            for index, item in enumerate(_read_items(reader)):
                try:
                    result = processor.process(item)
                except Exception:
                    outcomes.handle_failure(index, self._failure_policy)
                else:
                    outcomes.record()
                    yield result
            outcomes.check(self._failure_threshold)
        else:
            tasks = (partial(_process_item, processor, item) for item in _read_items(reader))
            with closing(
                self._scheduler.iterate_results(
                    tasks, failure_policy=self._failure_policy, failure_threshold=self._failure_threshold
                )
            ) as results:
                yield from results
