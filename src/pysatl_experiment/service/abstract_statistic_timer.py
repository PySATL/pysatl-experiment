"""Replaceable clock boundary for measuring statistic calls."""

from abc import ABC, abstractmethod

from pysatl_experiment.service.abstract_criterion import AbstractCriterion
from pysatl_experiment.types.sample import Sample


class AbstractStatisticTimer(ABC):
    """Measure total duration without constructing criteria or accessing storage."""

    @abstractmethod
    def measure(self, criterion: AbstractCriterion, sample: Sample, calls_count: int) -> int:
        """Return the nonnegative duration of the requested calls in nanoseconds."""
