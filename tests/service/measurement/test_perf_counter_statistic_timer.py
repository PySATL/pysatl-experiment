"""Direct-call timing with deterministic clocks and validated call counts."""

from typing import cast
from unittest.mock import create_autospec

import numpy as np
import pytest

from pysatl_experiment.service import AbstractCriterion
from pysatl_experiment.service.measurement import PerfCounterStatisticTimer
from pysatl_experiment.types import Sample


@pytest.mark.parametrize("calls_count,clock,expected_calls", [(1, [100, 175], 1), (3, [200, 500], 3)])
def test_timer_measures_single_calls_and_calibrated_blocks(
    monkeypatch: pytest.MonkeyPatch, calls_count: int, clock: list[int], expected_calls: int
) -> None:
    """Both branches time exactly the requested statistic executions."""
    criterion = create_autospec(AbstractCriterion, instance=True)
    criterion.execute_statistic.return_value = 1.0
    clock_values = iter(clock)
    monkeypatch.setattr(
        "pysatl_experiment.service.measurement.perf_counter_statistic_timer.perf_counter_ns",
        lambda: next(clock_values),
    )
    sample = Sample(np.array([1.0, 2.0]))
    elapsed = PerfCounterStatisticTimer().measure(criterion, sample, calls_count)
    assert elapsed == clock[-1] - clock[0]
    assert criterion.execute_statistic.call_count == expected_calls
    criterion.execute_statistic.assert_called_with(sample)


@pytest.mark.parametrize("calls_count", [True, 0, -1, 1.5, "1"])
def test_timer_rejects_non_positive_and_non_integer_counts_before_clock(calls_count: object) -> None:
    """Invalid counts never invoke either the clock or the criterion."""
    criterion = create_autospec(AbstractCriterion, instance=True)
    sample = Sample(np.array([1.0]))
    with pytest.raises(ValueError, match="positive integer"):
        PerfCounterStatisticTimer().measure(criterion, sample, cast(int, calls_count))
    criterion.execute_statistic.assert_not_called()


def test_timer_propagates_statistic_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """A statistic exception is not converted into a fabricated duration."""
    criterion = create_autospec(AbstractCriterion, instance=True)
    criterion.execute_statistic.side_effect = RuntimeError("statistic failed")
    monkeypatch.setattr(
        "pysatl_experiment.service.measurement.perf_counter_statistic_timer.perf_counter_ns",
        lambda: 100,
    )
    with pytest.raises(RuntimeError, match="statistic failed"):
        PerfCounterStatisticTimer().measure(criterion, Sample(np.array([1.0])), 1)
