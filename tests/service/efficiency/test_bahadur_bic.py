"""Tests for Bahadur efficiency estimation using BIC."""

import pytest

from pysatl_experiment.service.efficiency.bahadur_bic import (
    fit_bahadur_bic,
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
