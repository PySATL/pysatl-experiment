"""Tests for Bahadur efficiency estimation using BIC."""

import pytest

from pysatl_experiment.service.efficiency.bahadur_bic import (
    fit_bahadur_bic,
    fit_bahadur_with_se,
)


SIZES = list(range(1000, 10001, 1000))


def test_bahadur_ks() -> None:
    """Check the linear model for KS."""
    counts = [
        28717,
        20596,
        12779,
        7764,
        4727,
        2837,
        1759,
        1024,
        646,
        345,
    ]

    slope, model = fit_bahadur_bic(SIZES, counts, 30000)

    assert model == "linear"
    assert slope == pytest.approx(0.0010040397, abs=1e-9)


def test_bahadur_cvm() -> None:
    """Check the logarithmic model for CvM."""
    counts = [
        11808,
        4113,
        1663,
        735,
        281,
        110,
        74,
        31,
        6,
        7,
    ]

    slope, model = fit_bahadur_bic(SIZES, counts, 30000)

    assert model == "log"
    assert slope == pytest.approx(0.0014752488, abs=1e-9)


def test_zero_counts() -> None:
    """Check that zero counts are included."""
    counts = [
        12000,
        6000,
        3000,
        1500,
        750,
        375,
        180,
        75,
        12,
        0,
    ]

    slope, _ = fit_bahadur_bic(SIZES, counts, 30000)

    without_zero, _ = fit_bahadur_bic(SIZES[:-1], counts[:-1], 30000)

    assert slope > 0
    assert slope != pytest.approx(without_zero)


@pytest.mark.parametrize(
    "counts",
    [
        [0] * 10,
        [1] * 4,
        [30001] * 10,
        [-1] * 10,
        [0.2] * 10,
    ],
)
def test_invalid_data(counts: list[int]) -> None:
    """Check invalid or insufficient input data."""
    with pytest.raises(ValueError):
        fit_bahadur_bic(SIZES, counts, 30000)


@pytest.mark.parametrize("count", [1, 2, 32, 320, 3200, 6400])
def test_constant_tail_has_exact_zero_slope(count: int) -> None:
    assert fit_bahadur_with_se([10, 20, 30, 40, 50, 60], [count] * 6, 12800) == (0.0, "linear", None)


def test_increasing_counts_after_two_sided_filtering() -> None:
    assert fit_bahadur_with_se([10, 20, 30, 40, 50, 60], [251, 1, 3, 5, 8, 250], 1000, two_sided=True) == (
        0.0,
        "linear",
        None,
    )


@pytest.mark.parametrize("factor", [1, 10**12])
def test_polynomial_decay_selects_log_boundary(factor: int) -> None:
    sizes = [factor * i for i in range(1, 7)]
    counts = [6000, 3000, 2000, 1500, 1200, 1000]
    assert fit_bahadur_with_se(sizes[::-1], counts[::-1], 24000) == (0.0, "log", None)


@pytest.mark.parametrize("counts", [[3200, 1600, 800, 400, 200, 100], [6000, 2999, 1999, 1499, 1199, 999]])
def test_positive_slope_survives_rescaling(counts: list[int]) -> None:
    sizes = [10, 20, 30, 40, 50, 60]
    factor = 10**12
    slope, model, se = fit_bahadur_with_se(sizes, counts, 24000)
    scaled, selected, scaled_se = fit_bahadur_with_se([n * factor for n in sizes], counts, 24000)
    assert slope > 0 and 0 < scaled < 1e-12
    assert selected == model
    assert scaled * factor == pytest.approx(slope, rel=1e-12, abs=0.0)
    assert se is not None and scaled_se is not None
    assert scaled_se * factor == pytest.approx(se, rel=1e-12, abs=0.0)


def test_not_enough_points_after_filtering() -> None:
    with pytest.raises(ValueError, match="five tail points"):
        fit_bahadur_with_se([10, 20, 30, 40, 50], [251, 1, 1, 1, 1], 1000, two_sided=True)


def test_log_boundary_with_strictly_positive_directional_derivative() -> None:
    # The tail flattens faster than the fitted log-only model predicts.
    counts = [6000, 2900, 1900, 1500, 1300, 1200]
    assert fit_bahadur_with_se([10, 20, 30, 40, 50, 60], counts, 24000) == (0.0, "log", None)


def test_exact_linear_score_preserves_one_count_difference_above_float_precision() -> None:
    count = 10**16
    sizes = [10, 20, 30, 40, 50, 60]
    decreasing = [count] * 5 + [count - 1]
    slope, model, _ = fit_bahadur_with_se(sizes, decreasing, 4 * count)
    assert model == "linear"
    assert 0 < slope < 1e-16
    assert fit_bahadur_with_se(sizes, decreasing[::-1], 4 * count) == (0.0, "linear", None)


def test_irregular_grid_profiles_intercept_for_shallow_decay() -> None:
    sizes = [66, 1059, 1403, 1660, 2295, 4190, 7229, 7486, 8402, 9662]
    counts = [3925, 3886, 3932, 3923, 3890, 3760, 3625, 3605, 3567, 3493]
    slope, model, se = fit_bahadur_with_se(sizes, counts, 10000)
    assert model == "linear"
    assert slope == pytest.approx(2.57911747e-5, rel=1e-6)
    assert se is not None and se > 0
