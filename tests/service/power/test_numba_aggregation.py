"""Compiled batch aggregation preserves critical boundaries and running means."""

from decimal import Decimal

import numpy as np
import pytest

from pysatl_experiment.persistence.models.power_calibration import PowerCalibration
from pysatl_experiment.service.power.power_calculation_service import PowerCalculationService
from pysatl_experiment.service.reporting.time_complexity_report_step import TimeComplexityReportStep
from pysatl_experiment.types.critical_value import AlternativeDirection, CalibrationIdentity


class TestNumbaAggregation:
    @pytest.mark.parametrize("size", [0, 1, 8, 9, 100, 1024])
    @pytest.mark.parametrize("tail", ["left", "right", "two_tailed"])
    def test_batch_counts_match_scalar_decisions(self, size: int, tail: AlternativeDirection) -> None:
        calibration = PowerCalibration(
            CalibrationIdentity("criterion", (), "{}", 8, tail),
            Decimal("0.05"),
            100,
            1.0 if tail in ("left", "two_tailed") else None,
            3.0 if tail in ("right", "two_tailed") else None,
        )
        values = np.random.default_rng(42).normal(2.0, 1.0, size=size).tolist()
        expected = sum(PowerCalculationService.rejects(value, calibration) for value in values)
        assert PowerCalculationService._count_batch_rejections(values, calibration) == expected

    @pytest.mark.parametrize("size", [0, 1, 8, 9, 16, 17, 100, 1024])
    def test_mean_dispatch_preserves_running_state(self, size: int) -> None:
        values = np.random.default_rng(42).uniform(0.0, 10.0, size=size).tolist()
        expected, count = 2.5, 7
        for value in values:
            count += 1
            expected += (value - expected) / count
        assert TimeComplexityReportStep._aggregate_window(values, 2.5, 7) == (expected, count)

    @pytest.mark.parametrize(
        ("lower", "upper", "expected"), [(1.0, None, 1), (None, 3.0, 1), (1.0, 3.0, 2), (2.0, 2.0, 4)]
    )
    def test_rejections_preserve_tail_and_boundaries(
        self, lower: float | None, upper: float | None, expected: int
    ) -> None:
        values = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
        values.setflags(write=False)
        assert PowerCalculationService._count_rejections(values, lower, upper) == expected
        np.testing.assert_array_equal(values, [0.0, 1.0, 2.0, 3.0, 4.0])

    def test_empty_batches_preserve_counts_and_mean(self) -> None:
        values = np.array([], dtype=np.float64)
        assert PowerCalculationService._count_rejections(values, 1.0, 3.0) == 0
        assert TimeComplexityReportStep._update_mean(values, 2.5, 10) == (2.5, 10)

    def test_mean_continues_across_batches_without_changing_operation_order(self) -> None:
        values = np.array([1e12, 1e-9, 2.0, 3e8, 9.0])
        expected, count = 0.0, 0
        for value in values.tolist():
            count += 1
            expected += (value - expected) / count
        mean, count = TimeComplexityReportStep._update_mean(values[:2], 0.0, 0)
        mean, count = TimeComplexityReportStep._update_mean(values[2:], mean, count)
        assert count == len(values)
        assert mean == expected
