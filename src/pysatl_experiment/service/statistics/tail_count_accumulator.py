"""Bounded aggregation of empirical tail counts."""

from collections.abc import Sequence
from math import isfinite
from operator import ge, le

from typing_extensions import override

from pysatl_experiment.service.abstract_item_writer import AbstractItemWriter
from pysatl_experiment.types.critical_value.alternative_direction import AlternativeDirection


class TailCountAccumulator(AbstractItemWriter[float]):
    """Count one tail across batches and defer two-sided selection until the end."""

    def __init__(self, threshold: float, tail: AlternativeDirection) -> None:
        if not isfinite(threshold):
            raise ValueError("A finite threshold is required")
        if tail not in ("left", "right", "two_tailed"):
            raise ValueError(f"Unsupported tail: {tail}")
        self._threshold = threshold
        self._tail = tail
        self._total = 0
        self._count = 0

    @override
    def write_batch(self, items: Sequence[float]) -> None:
        """Include ties in each one-sided test and in the empirical CDF."""
        in_tail = ge if self._tail == "right" else le
        count = 0
        for value in items:
            if not isfinite(value):
                raise ValueError("Finite null statistics are required")
            if in_tail(value, self._threshold):
                count += 1
        self._count += count
        self._total += len(items)

    def result(self) -> int:
        """Return the undoubled count for the binomial likelihood."""
        if not self._total:
            raise ValueError("At least one null statistic is required")
        if self._tail == "two_tailed":
            # The backend uses min(F(t), 1 - F(t)), so the upper tail excludes ties.
            return min(self._count, self._total - self._count)
        return self._count
