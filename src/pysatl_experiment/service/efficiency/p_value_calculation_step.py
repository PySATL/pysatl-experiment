"""Estimate raw tail probabilities using the installed criterion backend."""

from __future__ import annotations

from math import inf, isfinite, nextafter
from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.persistence.abstract_p_value_dao import AbstractPValueDAO
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.types.critical_value.alternative_direction import AlternativeDirection
from pysatl_experiment.types.efficiency.p_value_point import PValuePoint
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.p_value_task import PValueTask


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
    from pysatl_experiment.factory.generation.pysatl_sample_generator_factory import PysatlSampleGeneratorFactory


def tail_count(null: list[float], threshold: float, tail: AlternativeDirection) -> int:
    """Recover the undoubled tail count, including ties on a right-tail threshold."""
    from pysatl_criterion.hypothesis_testing.alternative_factory.alternative_factories import AbstractAlternativeFactory
    from pysatl_criterion.statistics.alternative import AlternativeType

    if not null or not isfinite(threshold) or not all(map(isfinite, null)):
        raise ValueError("A finite threshold and finite null statistics are required")
    factory = AbstractAlternativeFactory.get_concrete_factory(AlternativeType(tail))
    # The backend uses 1 - F(t). Move by one float to include values equal to t.
    value = nextafter(threshold, -inf) if tail == "right" else threshold
    probability = factory.get_p_value_calculator().calculate(null, value)
    return round(probability * len(null) / (2 if tail == "two_tailed" else 1))


class PValueCalculationStep(AbstractExperimentStep):
    """Reuse an exact checkpoint or generate one sample at a time under H0."""

    def __init__(
        self, generators: PysatlSampleGeneratorFactory, criteria: AbstractCriterionFactory, points: AbstractPValueDAO
    ) -> None:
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
        source = IndexedSampleGenerator(self._generators.create(task.hypothesis), task.hypothesis, task.seed)
        null = [criterion.execute_statistic(source.generate(n, i)) for i in range(task.samples_count)]
        count = tail_count(null, threshold, task.tail)
        self._points.write(
            task.experiment_name, task.point_id, PValuePoint(n, task.samples_count, threshold, count, task.tail)
        )
