"""Monotonic nanosecond timing of direct calls and calibrated blocks."""

from time import perf_counter_ns

from typing_extensions import override

from pysatl_experiment.service.abstract_criterion import AbstractCriterion
from pysatl_experiment.service.abstract_statistic_timer import AbstractStatisticTimer
from pysatl_experiment.types.sample import Sample


class PerfCounterStatisticTimer(AbstractStatisticTimer):
    """Retain Python loop and adapter overhead without automatic subtraction."""

    @override
    def measure(self, criterion: AbstractCriterion, sample: Sample, calls_count: int) -> int:
        """Time only statistic calls; a single call does not enter a Python loop."""
        if isinstance(calls_count, bool) or not isinstance(calls_count, int) or calls_count <= 0:
            raise ValueError("calls_count must be a positive integer")
        if calls_count == 1:
            start = perf_counter_ns()
            criterion.execute_statistic(sample)
            return perf_counter_ns() - start
        start = perf_counter_ns()
        for _ in range(calls_count):
            criterion.execute_statistic(sample)
        return perf_counter_ns() - start
