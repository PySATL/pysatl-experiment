"""Estimate the type-II error exponent using weighted least squares."""

from collections.abc import Sequence
from statistics import NormalDist

import numpy as np
from typing_extensions import override

from pysatl_experiment.service.abstract_efficiency_estimator import AbstractEfficiencyEstimator
from pysatl_experiment.types.efficiency.efficiency_estimate import EfficiencyEstimate
from pysatl_experiment.types.efficiency.power_point import PowerPoint


class HodgesLehmannEstimator(AbstractEfficiencyEstimator):
    """Fit the exponential decay of the type-II error at fixed significance."""

    @override
    def estimate(self, points: Sequence[PowerPoint], min_power: float) -> EfficiencyEstimate:
        """Fit a weighted slope using the number of trials at each sample size."""
        selected = tuple(point for point in points if 0 < point.power < 1 and point.power >= min_power)
        if len({point.sample_size for point in selected}) < 3:
            raise ValueError("Hodges-Lehmann efficiency requires three distinct eligible sample sizes")
        sizes = np.asarray([p.sample_size for p in selected], dtype=float)
        powers = np.asarray([p.power for p in selected])
        counts = np.asarray([p.samples_count for p in selected], dtype=float)
        errors = np.log1p(-powers)
        weights = counts * (1 - powers) / powers
        centered = sizes - np.average(sizes, weights=weights)
        error_centered = errors - np.average(errors, weights=weights)
        spread = float(np.dot(weights, centered**2))
        if not np.isfinite(spread) or spread <= 0:
            raise ValueError("Hodges-Lehmann fit has a degenerate sample-size range")
        slope = float(np.dot(weights * centered, error_centered) / spread)
        # Delta-method weights already include the binomial variance scale.
        # With an intercept, the slope variance is the reciprocal weighted spread.
        rho = -slope
        standard_error = float(1.0 / np.sqrt(spread))
        margin = NormalDist().inv_cdf(0.975) * standard_error
        return EfficiencyEstimate(rho, standard_error, (rho - margin, rho + margin), selected)
