"""Execute prepared generation intervals through the shared batch mechanism."""

from __future__ import annotations

from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.exception.generator_resolution_error import GeneratorResolutionError
from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.abstract_item_writer import AbstractItemWriter
from pysatl_experiment.service.generation.generation_batch import GenerationBatch
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.service.generation.sample_generation_processor import SampleGenerationProcessor
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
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
        self._generators = generator_factory
        self._batch = GenerationBatch[GeneratedSample](
            writer, batch_runner_factory, progress=progress, durable_writes=durable_writes
        )

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Validate the planned series and generate only its assigned index interval."""
        if not isinstance(task, GenerationTask):
            raise TypeError("GenerationStep requires a GenerationTask")
        if task.samples.series_id != IndexedSampleGenerator.series_id_for(
            task.generator_spec, task.seed, purpose=task.purpose
        ):
            raise GeneratorResolutionError("Generation task series does not match its specification, seed and purpose")
        if task.samples.sample_index_start == task.samples.sample_index_stop:
            return
        native = self._generators.create(task.generator_spec)
        generator = IndexedSampleGenerator(native, task.generator_spec, task.seed, purpose=task.purpose)
        self._batch.run(task, SampleGenerationProcessor(generator))
