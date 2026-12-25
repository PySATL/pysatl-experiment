"""Verify the analytic Kullback-Leibler exponent for normal families."""

import math
from decimal import Decimal, localcontext
from sys import float_info

import pytest

from pysatl_experiment.service.efficiency.normal_location_scale_exponent import NormalLocationScaleExponent
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig


def _normal(mean: float, var: float) -> DistributionConfig:
    return DistributionConfig(distribution_type="normal", distribution_params={"mean": mean, "var": var})


def test_identical_distributions_give_zero_exponent() -> None:
    provider = NormalLocationScaleExponent()
    assert provider.exponent(_normal(0.0, 1.0), _normal(0.0, 1.0)) == 0.0


def test_shifted_mean_gives_quadratic_exponent() -> None:
    provider = NormalLocationScaleExponent()
    # KL(N(0, 1) || N(d, 1)) = d^2 / 2.
    assert provider.exponent(_normal(0.0, 1.0), _normal(2.0, 1.0)) == pytest.approx(2.0)


@pytest.mark.parametrize(
    ("null_var", "alternative_mean", "alternative_var", "expected"),
    [
        (1.0, 0.0, 4.0, 0.3181471805599453),
        (4.0, 0.0, 1.0, 0.8068528194400547),
        (1.0, 1.0, 4.0, 0.4431471805599453),
        (1e-20, 0.0, 1.0, 10 * math.log(10) - 0.5),
    ],
)
def test_kl_from_null_to_alternative(
    null_var: float, alternative_mean: float, alternative_var: float, expected: float
) -> None:
    provider = NormalLocationScaleExponent()
    actual = provider.exponent(_normal(0.0, null_var), _normal(alternative_mean, alternative_var))
    assert actual == pytest.approx(expected)


def test_supports_requires_normal_pair_with_mean_and_variance() -> None:
    provider = NormalLocationScaleExponent()
    assert provider.supports(_normal(0.0, 1.0), _normal(1.0, 2.0))


def test_rejects_non_normal_and_incomplete_parameters() -> None:
    provider = NormalLocationScaleExponent()
    assert not provider.supports(
        DistributionConfig(distribution_type="exponential", distribution_params={"rate": 1.0}),
        _normal(0.0, 1.0),
    )
    assert not provider.supports(
        DistributionConfig(distribution_type="normal", distribution_params={"mean": 0.0}),
        _normal(0.0, 1.0),
    )
    assert not provider.supports(_normal(0.0, -1.0), _normal(0.0, 1.0))


def test_exponent_raises_for_unsupported_pair() -> None:
    provider = NormalLocationScaleExponent()
    with pytest.raises(ValueError, match="normal hypothesis and alternative"):
        provider.exponent(
            DistributionConfig(distribution_type="uniform", distribution_params={}),
            _normal(0.0, 1.0),
        )


def _reference_kl(mean_0: float, var_0: float, mean_1: float, var_1: float) -> Decimal:
    with localcontext() as context:
        context.prec = 90
        ratio = Decimal.from_float(var_0) / Decimal.from_float(var_1)
        difference = Decimal.from_float(mean_0) - Decimal.from_float(mean_1)
        return (ratio - 1 - ratio.ln() + difference**2 / Decimal.from_float(var_1)) / 2


@pytest.mark.parametrize(
    ("mean_0", "var_0", "mean_1", "var_1"),
    [
        (0.0, 1e308, 0.0, 0.5),
        (0.0, float_info.max, 0.0, 0.5),
        (0.0, 1.0, 0.0, 1e-308),
        (0.0, math.ulp(0.0), 0.0, float_info.max),
        (0.0, math.ulp(0.0), 0.0, 1.5),
        (0.0, 3 * math.ulp(0.0), 0.0, math.ulp(0.0)),
        (0.0, 1.0, 0.0, math.nextafter(1.0, 0.0)),
        (0.0, 1.0, 0.0, math.nextafter(1.0, math.inf)),
        (0.0, 1e308, 0.0, math.nextafter(1e308, math.inf)),
        (0.0, 1e-300, 0.0, math.nextafter(1e-300, 0.0)),
        (1.5e154, 1.0, 0.0, 1.0),
        # Squaring the rounded standardized mean alone would overflow.
        (2.6882571309579946e153, 0.0201, 0.0, 0.0201),
        (1e308, 1e308, -1e308, 1.5e308),
        (1e308, 1e308, math.nextafter(1e308, 0.0), 1e308),
        (1e-200, 1e-300, 0.0, 1e-300),
        (1e-161, 1.0, 0.0, 1.0),
        (0.25, 1.0, -0.75, 0.5),
    ],
)
def test_extreme_inputs_match_decimal(mean_0: float, var_0: float, mean_1: float, var_1: float) -> None:
    expected = float(_reference_kl(mean_0, var_0, mean_1, var_1))
    actual = NormalLocationScaleExponent().exponent(_normal(mean_0, var_0), _normal(mean_1, var_1))
    assert math.isfinite(actual) and actual > 0
    assert actual == pytest.approx(expected, rel=1e-12, abs=0.0)


@pytest.mark.parametrize("boundary", [0.5, 0.99, 1.01, 2.0])
def test_scale_branches_agree_with_decimal(boundary: float) -> None:
    for variance in (math.nextafter(boundary, 0.0), boundary, math.nextafter(boundary, math.inf)):
        expected = float(_reference_kl(0.0, variance, 0.0, 1.0))
        actual = NormalLocationScaleExponent().exponent(_normal(0.0, variance), _normal(0.0, 1.0))
        assert actual == pytest.approx(expected, rel=1e-12, abs=0.0)


@pytest.mark.parametrize(
    ("mean_0", "var_0", "mean_1", "var_1"),
    [(0.0, 1e308, 0.0, 0.1), (1e308, 1.0, -1e308, 1.0), (1.5e154, 1e308, 0.0, 0.75)],
)
def test_true_overflow_is_explicit(mean_0: float, var_0: float, mean_1: float, var_1: float) -> None:
    assert _reference_kl(mean_0, var_0, mean_1, var_1) > Decimal.from_float(float_info.max)
    with pytest.raises(OverflowError, match="KL divergence"):
        NormalLocationScaleExponent().exponent(_normal(mean_0, var_0), _normal(mean_1, var_1))
