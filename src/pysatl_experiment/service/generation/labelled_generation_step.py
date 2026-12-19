"""Execute prepared generation intervals through the shared batch mechanism."""

from __future__ import annotations

from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.persistence.models.labelled_sample import LabelledSample
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.abstract_item_writer import AbstractItemWriter
from pysatl_experiment.service.generation.generation_batch import GenerationBatch
from pysatl_experiment.service.generation.labelled_sample_processor import LabelledSampleProcessor
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.labelled_generation_task import LabelledGenerationTask


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_batch_runner_factory import AbstractBatchRunnerFactory
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


class LabelledGenerationStep(AbstractExperimentStep):
    """Execute exact assigned work without planning, querying gaps, or opening a DB."""

    def __init__(
        self,
        generator_factory: AbstractSampleGeneratorFactory,
        writer: AbstractItemWriter[LabelledSample],
        batch_runner_factory: AbstractBatchRunnerFactory,
        *,
        progress: AbstractProgressObserver | None = None,
        durable_writes: bool = True,
    ) -> None:
        self._generators = generator_factory
        self._batch = GenerationBatch[LabelledSample](
            writer, batch_runner_factory, progress=progress, durable_writes=durable_writes
        )

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Generate only its assigned index interval."""
        if not isinstance(task, LabelledGenerationTask):
            raise TypeError("LabelledGenerationStep requires a LabelledGenerationTask")
        self._batch.run(task, LabelledSampleProcessor(task, self._generators))
