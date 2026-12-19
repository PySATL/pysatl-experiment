"""Execute prepared generation intervals through the shared batch mechanism."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Generic, TypeVar

from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey
from pysatl_experiment.service.abstract_item_processor import AbstractItemProcessor
from pysatl_experiment.service.abstract_item_writer import AbstractItemWriter
from pysatl_experiment.service.batch.writer.db_batch_item_writer import DbBatchItemWriter
from pysatl_experiment.service.generation.generation_key_reader import GenerationKeyReader
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.batch_progress_observer import BatchProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.types.planning.generation_task import GenerationTask


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_batch_runner_factory import AbstractBatchRunnerFactory


RecordT = TypeVar("RecordT", bound=GeneratedSample)


class GenerationBatch(Generic[RecordT]):
    """Share bounded generation, parallel workers and progress across sample types."""

    def __init__(
        self,
        writer: AbstractItemWriter[RecordT],
        batch_runner_factory: AbstractBatchRunnerFactory,
        *,
        progress: AbstractProgressObserver | None = None,
        durable_writes: bool = False,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._durable_writes = durable_writes
        self._writer = writer
        self._runners = batch_runner_factory

    def run(self, task: GenerationTask, processor: AbstractItemProcessor[GeneratedSampleKey, RecordT]) -> None:
        """Process one bounded assignment and report progress after successful writes."""
        reader = GenerationKeyReader(task.samples)
        start, stop = task.samples.sample_index_start, task.samples.sample_index_stop
        if start is None or stop is None:
            raise ValueError("Generation requires a bounded sample interval")
        with self._progress.open("Generation", total=stop - start, unit="samples") as scope:

            def write(items: Sequence[RecordT]) -> None:
                self._writer.write_batch(items)
                if self._durable_writes:
                    scope.persisted(len(items))

            with self._runners.create(
                write_batch_size=task.write_batch_size,
                parallel_workers=task.parallel_workers,
                failure_policy=task.failure_policy,
                failure_threshold=task.failure_threshold,
            ) as runner:
                runner.run(
                    reader,
                    DbBatchItemWriter(write),
                    processor=processor,
                    observer=BatchProgressObserver(scope),
                )
