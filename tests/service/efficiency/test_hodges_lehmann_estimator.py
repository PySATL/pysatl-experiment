"""Verify the weighted efficiency estimate and its input requirements."""

import math

import numpy as np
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
    # The inverse slope information for weights 100, 200/3, 40/7.
    expected_se = math.sqrt(181 / 980000)
    margin = 1.959963984540054 * expected_se
    assert estimate.standard_error == pytest.approx(expected_se)
    assert estimate.confidence_interval == pytest.approx((estimate.rho - margin, estimate.rho + margin))
    assert estimate.points == points[:3]


def test_requires_three_distinct_eligible_sizes() -> None:
    points = (
        PowerPoint(10, "a", 100, 50),
        PowerPoint(10, "b", 200, 150),
        PowerPoint(20, "c", 40, 35),
    )
    with pytest.raises(ValueError, match="three distinct"):
        HodgesLehmannEstimator().estimate(points, 0.4)


def test_quadrupling_trials_halves_standard_error() -> None:
    points = (PowerPoint(10, "a", 8, 4), PowerPoint(20, "b", 8, 6), PowerPoint(30, "c", 8, 7))
    larger = tuple(PowerPoint(p.sample_size, p.result_id, 4 * p.samples_count, 4 * p.rejected_count) for p in points)
    estimator = HodgesLehmannEstimator()
    original = estimator.estimate(points, 0.4)
    repeated = estimator.estimate(larger, 0.4)
    assert original.confidence_interval[0] < 0 < original.rho
    assert repeated.rho == pytest.approx(original.rho)
    assert repeated.standard_error == pytest.approx(original.standard_error / 2)


@pytest.mark.parametrize("trials", [(1000, 1000, 1000), (800, 1200, 2000, 3200, 6400)])
def test_delta_interval_coverage(trials: tuple[int, ...]) -> None:
    """Check nominal coverage on independent binomial curves away from selection boundaries."""
    rng = np.random.default_rng(42)
    sizes = range(10, 10 * len(trials) + 1, 10)
    rho = math.log(2) / 10
    powers = [1 - math.exp(-rho * n) for n in sizes]
    repetitions = 10000
    estimator = HodgesLehmannEstimator()
    covered = 0
    for counts in rng.binomial(trials, powers, size=(repetitions, len(trials))):
        points = tuple(PowerPoint(n, str(n), total, int(k)) for n, total, k in zip(sizes, trials, counts, strict=True))
        lower, upper = estimator.estimate(points, 0.4).confidence_interval
        covered += lower <= rho <= upper

    # Allow four Monte Carlo standard errors around nominal coverage.
    tolerance = 4 * math.sqrt(0.95 * 0.05 / repetitions)
    assert covered / repetitions == pytest.approx(0.95, abs=tolerance)
