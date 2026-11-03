"""Adapt pysatl-criterion statistic calls to immutable samples."""

from __future__ import annotations

from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.service.abstract_criterion import AbstractCriterion
from pysatl_experiment.types.sample import Sample


if TYPE_CHECKING:
    from pysatl_criterion.statistics import AbstractGoodnessOfFitStatistic


class PysatlCriterion(AbstractCriterion):
    """Pass the read-only float64 array directly, without copying in the timed call.

    Criteria requiring writable input fail rather than silently modifying or
    copying observations. The caller owns this instance and its execution order.
    """

    def __init__(self, criterion: AbstractGoodnessOfFitStatistic) -> None:
        self._criterion = criterion

    @override
    def execute_statistic(self, sample: Sample) -> float:
        """Delegate statistic calculation, preserving native calculation errors."""
        return float(self._criterion.execute_statistic(rvs=sample.values))
