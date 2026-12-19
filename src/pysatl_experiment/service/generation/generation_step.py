"""Execute prepared generation intervals through the shared batch mechanism."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.exception.generator_resolution_error import GeneratorResolutionError
from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.abstract_item_writer import AbstractItemWriter
from pysatl_experiment.service.batch.writer.db_batch_item_writer import DbBatchItemWriter
from pysatl_experiment.service.generation.generation_key_reader import GenerationKeyReader
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.service.generation.sample_generation_processor import SampleGenerationProcessor
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.batch_progress_observer import BatchProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.generation_task import GenerationTask


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_batch_runner_factory import AbstractBatchRunnerFactory
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


class GenerationStep(AbstractExperimentStep):
    """Execute exact assigned work without planning, querying gaps, or opening a DB."""

    def __init__(
        self,
        generator_factory: AbstractSampleGeneratorFactory,
        writer: AbstractItemWriter[GeneratedSample],
        batch_runner_factory: AbstractBatchRunnerFactory,
        *,
        progress: AbstractProgressObserver | None = None,
        durable_writes: bool = False,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._durable_writes = durable_writes
        self._generators = generator_factory
        self._writer = writer
        self._runners = batch_runner_factory

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Validate the planned series and generate only its assigned index interval."""
        if not isinstance(task, GenerationTask):
            raise TypeError("GenerationStep requires a GenerationTask")
        if task.samples.series_id != IndexedSampleGenerator.series_id_for(task.generator_spec, task.seed):
            raise GeneratorResolutionError("Generation task series does not match its specification and seed")
        if task.samples.sample_index_start == task.samples.sample_index_stop:
            return
        native = self._generators.create(task.generator_spec)
        generator = IndexedSampleGenerator(native, task.generator_spec, task.seed)
        reader = GenerationKeyReader(task.samples)
        processor = SampleGenerationProcessor(generator)
        start, stop = task.samples.sample_index_start, task.samples.sample_index_stop
        if start is None or stop is None:
            raise ValueError("Generation requires a bounded sample interval")
        with self._progress.open("Generation", total=stop - start, unit="samples") as scope:

            def write(items: Sequence[GeneratedSample]) -> None:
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
