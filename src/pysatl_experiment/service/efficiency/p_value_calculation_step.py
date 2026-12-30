"""Estimate raw tail probabilities using the installed criterion backend."""

from __future__ import annotations

from collections.abc import Iterable
from math import isfinite
from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.persistence.abstract_p_value_dao import AbstractPValueDAO
from pysatl_experiment.service.abstract_batch_runner import AbstractBatchRunner
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.batch.batch_runner import BatchRunner
from pysatl_experiment.service.batch.reader.iterable_item_reader import IterableItemReader
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.service.statistics.tail_count_accumulator import TailCountAccumulator
from pysatl_experiment.types.critical_value.alternative_direction import AlternativeDirection
from pysatl_experiment.types.efficiency.p_value_point import PValuePoint
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.p_value_task import PValueTask


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
    from pysatl_experiment.factory.generation.pysatl_sample_generator_factory import PysatlSampleGeneratorFactory


def tail_count(
    null: Iterable[float], threshold: float, tail: AlternativeDirection, runner: AbstractBatchRunner | None = None
) -> int:
    """Reduce a single pass over the null statistics to an undoubled count."""
    accumulator = TailCountAccumulator(threshold, tail)
    if runner is None:
        runner = BatchRunner()
    runner.run(IterableItemReader(null), accumulator)
    return accumulator.result()


class PValueCalculationStep(AbstractExperimentStep):
    """Reuse an exact checkpoint or generate one sample at a time under H0."""

    def __init__(
        self,
        generators: PysatlSampleGeneratorFactory,
        criteria: AbstractCriterionFactory,
        points: AbstractPValueDAO,
        runner: AbstractBatchRunner | None = None,
    ) -> None:
        self._runner = runner
        self._generators, self._criteria, self._points = generators, criteria, points

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Calculate the threshold on a single deterministic H1 sample."""
        if not isinstance(task, PValueTask):
            raise TypeError("Expected PValueTask")
        if self._points.read(task.experiment_name, task.point_id) is not None:
            return
        from pysatl_experiment.service.efficiency.quantiles import quantiles

        n = task.sample_size
        criterion = self._criteria.create(task.criterion)
        alternative = self._generators.create_native(task.distribution)
        threshold = criterion.execute_statistic(quantiles(alternative, n))
        if not isfinite(threshold):
            raise ValueError(f"Nonfinite threshold for {task.criterion.criterion_code}, n={n}")
        source = IndexedSampleGenerator(
            self._generators.create(task.hypothesis),
            task.hypothesis,
            task.seed,
            purpose=IndexedSampleGenerator.BAHADUR_NULL,
        )
        null = (criterion.execute_statistic(source.generate(n, i)) for i in range(task.samples_count))
        count = tail_count(null, threshold, task.tail, self._runner)
        self._points.write(
            task.experiment_name, task.point_id, PValuePoint(n, task.samples_count, threshold, count, task.tail)
        )
