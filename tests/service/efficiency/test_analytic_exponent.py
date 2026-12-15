"""Verify the analytic Kullback-Leibler exponent for normal families."""

import math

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
    # KL(N(d, 1) || N(0, 1)) = d^2 / 2.
    assert provider.exponent(_normal(0.0, 1.0), _normal(2.0, 1.0)) == pytest.approx(2.0)


def test_pure_scale_family() -> None:
    provider = NormalLocationScaleExponent()
    # KL(N(0, 4) || N(0, 1)) = 0.5 * (4 - 1 - ln 4).
    assert provider.exponent(_normal(0.0, 1.0), _normal(0.0, 4.0)) == pytest.approx(0.5 * (4.0 - 1.0 - math.log(4.0)))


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
