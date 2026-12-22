"""Check midpoint samples, tail conventions and the conditional fit."""

import numpy as np
import pytest
from pysatl_criterion.generator import generators as g
from scipy.special import ndtr

from pysatl_experiment.service.efficiency.bahadur_estimator import BahadurEstimator
from pysatl_experiment.service.efficiency.p_value_calculation_step import tail_count
from pysatl_experiment.service.efficiency.quantiles import quantiles
from pysatl_experiment.types.efficiency.p_value_point import PValuePoint


def test_quantiles() -> None:
    u = (np.arange(10) + 0.5) / 10
    sample = quantiles(g.NormalGenerator(mean=0.1, var=4), 10)
    np.testing.assert_allclose(ndtr((sample.values - 0.1) / 2), u)
    np.testing.assert_allclose(quantiles(g.UniformGenerator(a=-3, b=2), 10).values, -3 + 5 * u)
    mixture = quantiles(g.MixConNormGenerator(p=0.3, a=2, b=3), 10).values
    np.testing.assert_allclose(0.7 * ndtr(mixture) + 0.3 * ndtr((mixture - 2) / 3), u)


def test_tail_counts() -> None:
    null = [1.0, 2.0, 2.0, 3.0]
    assert tail_count(null, 2, "right") == 3
    assert tail_count(null, 2, "left") == 3
    assert tail_count(null, 4, "right") == 0
    k = tail_count(null, 2, "two_tailed")
    assert k == 1
    assert PValuePoint(30, 4, 2, k, "two_tailed").p_value == 0.5
    with pytest.raises(ValueError):
        tail_count([1, np.nan], 0, "left")


def test_conditional_se_and_zero() -> None:
    points = tuple(
        PValuePoint(1000 * i, 30000, 0.2, k, "right")
        for i, k in enumerate([28717, 20596, 12779, 7764, 4727, 2837, 1759, 1024, 646, 345], start=1)
    )
    estimate = BahadurEstimator().estimate(points)
    assert estimate.standard_error is not None and estimate.standard_error > 0
    assert estimate.confidence_interval == pytest.approx(
        (estimate.rho - 1.96 * estimate.standard_error, estimate.rho + 1.96 * estimate.standard_error)
    )
    assert estimate.model == "linear"
    with_zero = BahadurEstimator().estimate((*points, PValuePoint(11000, 30000, 0.2, 0, "right")))
    assert with_zero.points[-1].p_value == 0
    assert np.isfinite(with_zero.rho)


def test_stored_zero_and_incompatible_observations() -> None:
    with pytest.raises(ValueError):
        PValuePoint(30, 4, 2, 3, "two_tailed")
    with pytest.raises(ValueError):
        BahadurEstimator().estimate((PValuePoint(20, 100, 1, 0, "right"), PValuePoint(40, 100, 2, 1, "left")))
    with pytest.raises(ValueError, match="five tail points"):
        BahadurEstimator().estimate(tuple(PValuePoint(i * 10, 100, 1, 0, "right") for i in range(1, 8)))
