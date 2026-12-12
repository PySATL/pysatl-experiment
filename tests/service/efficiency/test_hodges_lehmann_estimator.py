"""Verify the weighted efficiency estimate and its input requirements."""

import math

import pytest

from pysatl_experiment.service.efficiency.hodges_lehmann_estimator import HodgesLehmannEstimator
from pysatl_experiment.types.efficiency.power_point import PowerPoint


def test_exact_exponential_curve_with_different_trial_counts() -> None:
    points = (
        PowerPoint(10, "a", 100, 50),
        PowerPoint(20, "b", 200, 150),
        PowerPoint(30, "c", 40, 35),
        PowerPoint(40, "d", 40, 40),
        PowerPoint(50, "e", 100, 1),
    )
    estimate = HodgesLehmannEstimator().estimate(points, 0.4)
    assert estimate.rho == pytest.approx(math.log(2) / 10)
    assert estimate.standard_error == pytest.approx(0)
    assert estimate.confidence_interval == pytest.approx((estimate.rho, estimate.rho))
    assert estimate.points == points[:3]


def test_requires_three_distinct_eligible_sizes() -> None:
    points = (
        PowerPoint(10, "a", 100, 50),
        PowerPoint(10, "b", 200, 150),
        PowerPoint(20, "c", 40, 35),
    )
    with pytest.raises(ValueError, match="three distinct"):
        HodgesLehmannEstimator().estimate(points, 0.4)
