"""Compare streamed counts with the original empirical CDF and bound peak allocations."""

import math
import tracemalloc

import numpy as np
import pytest
from pysatl_criterion.hypothesis_testing.alternative_factory.alternative_factories import AbstractAlternativeFactory
from pysatl_criterion.statistics.alternative import AlternativeType

from pysatl_experiment.service.batch.batch_runner import BatchRunner
from pysatl_experiment.service.efficiency.p_value_calculation_step import tail_count
from pysatl_experiment.types.critical_value.alternative_direction import AlternativeDirection


@pytest.mark.parametrize("tail", ["left", "right", "two_tailed"])
@pytest.mark.parametrize("batch_size", [1, 7, 1000])
def test_matches_backend(tail: AlternativeDirection, batch_size: int) -> None:
    factory = AbstractAlternativeFactory.get_concrete_factory(AlternativeType(tail))
    calculator = factory.get_p_value_calculator()
    runner = BatchRunner(write_batch_size=batch_size)
    rng = np.random.default_rng(42)
    for values in (
        [0.0] * 11,
        [math.nextafter(0.0, -math.inf), 0.0, 0.0, math.nextafter(0.0, math.inf)],
        sorted(rng.normal(size=101).tolist()),
        rng.integers(-3, 4, size=103).astype(float).tolist(),
    ):
        for threshold in (-10.0, 0.0, 1.0, 10.0):
            # Reproduce the original adjustment for an inclusive right tail.
            value = math.nextafter(threshold, -math.inf) if tail == "right" else threshold
            probability = calculator.calculate(values, value)
            expected = round(probability * len(values) / (2 if tail == "two_tailed" else 1))
            assert tail_count(iter(values), threshold, tail, runner) == expected


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_rejects_nonfinite_input(value: float) -> None:
    runner = BatchRunner(write_batch_size=2)
    with pytest.raises(ValueError, match="threshold"):
        tail_count([1.0], value, "left", runner)
    with pytest.raises(ValueError, match="statistics"):
        tail_count([1.0, 2.0, value], 0.0, "right", runner)


def test_empty_stream() -> None:
    with pytest.raises(ValueError, match="At least one"):
        tail_count([], 0.0, "two_tailed", BatchRunner())


def _peak_bytes(size: int) -> int:
    runner = BatchRunner(write_batch_size=128)
    tracemalloc.start()
    try:
        count = tail_count((float(i) for i in range(size)), size / 2, "right", runner)
        assert count == size // 2
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def test_peak_memory_stays_bounded_across_batches() -> None:
    small = _peak_bytes(10_000)
    large = _peak_bytes(1_000_000)
    # Even a list of one million references alone would need several MiB.
    assert large < small + 256 * 1024
