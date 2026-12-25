"""Analytic Hodges-Lehmann exponent for the normal location-scale family."""

import math
from fractions import Fraction
from sys import float_info

from typing_extensions import override

from pysatl_experiment.service.abstract_analytic_exponent import AbstractAnalyticExponent
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig


class NormalLocationScaleExponent(AbstractAnalyticExponent):
    """Compute the Kullback-Leibler rate for normal hypothesis and alternative.

    For simple hypotheses at fixed significance, this is the optimal
    type-II error exponent. A particular test may have a lower exponent.
    """

    @override
    def supports(self, hypothesis: DistributionConfig, alternative: DistributionConfig) -> bool:
        """Support pairs of normal distributions with named mean and variance."""
        return self._family_parameters(hypothesis) is not None and self._family_parameters(alternative) is not None

    @override
    def exponent(self, hypothesis: DistributionConfig, alternative: DistributionConfig) -> float:
        """Return ``KL(F_hypothesis || F_alternative)`` for normal families.

        Parameters
        ----------
        hypothesis : DistributionConfig
            Parameters of the null distribution.
        alternative : DistributionConfig
            Parameters of the alternative distribution.

        Returns
        -------
        float
            The Kullback-Leibler divergence.

        Raises
        ------
        ValueError
            If either config is not a normal distribution with named
            ``mean`` and ``var`` parameters.
        OverflowError
            If the divergence exceeds the finite float range.
        """
        null = self._family_parameters(hypothesis)
        other = self._family_parameters(alternative)
        if null is None or other is None:
            raise ValueError("Normal location-scale exponent requires normal hypothesis and alternative")
        mean_0, var_0 = null
        mean_1, var_1 = other
        result = self._scale_divergence(var_0, var_1) + self._location_divergence(mean_0, mean_1, var_1)
        if result >= float_info.max / 2:
            # Rounding sqrt(var_1) can push a representable square over the limit.
            # At this scale the logarithmic correction is much smaller than one ulp.
            difference = Fraction(mean_0) - Fraction(mean_1)
            leading = (Fraction(var_0) + difference**2) / (2 * Fraction(var_1))
            try:
                return float(leading)
            except OverflowError as error:
                raise OverflowError("Normal KL divergence exceeds the finite float range") from error
        return result

    @staticmethod
    def _scale_divergence(var_0: float, var_1: float) -> float:
        """Evaluate (r - 1 - log(r)) / 2 for the variance ratio r."""
        ratio = var_0 / var_1
        if not 0.5 <= ratio <= 2.0:
            # A subnormal ratio can lose significant digits or round to zero.
            log_ratio = (
                math.log(ratio) if float_info.min <= ratio <= float_info.max else math.log(var_0) - math.log(var_1)
            )
            half_ratio = ratio * 0.5 if math.isfinite(ratio) else (0.5 * var_0) / var_1
            return half_ratio - 0.5 * (1.0 + log_ratio)

        x = (var_0 - var_1) / var_1
        if abs(x) >= 0.01:
            return 0.5 * (x - math.log1p(x))

        # Expand through x**10 to avoid cancellation even for adjacent floats.
        polynomial = 1.0 / 10
        for degree in range(9, 1, -1):
            polynomial = 1.0 / degree - x * polynomial
        return 0.5 * x * x * polynomial

    @staticmethod
    def _location_divergence(mean_0: float, mean_1: float, var_1: float) -> float:
        """Standardize before squaring and halve before the final product."""
        scale = math.sqrt(var_1)
        difference = mean_0 - mean_1
        if math.isfinite(difference):
            shift = difference / scale
        else:
            # Opposite signs can overflow the subtraction before scaling.
            shift = mean_0 / scale - mean_1 / scale
        return (0.5 * shift) * shift

    @staticmethod
    def _family_parameters(config: DistributionConfig) -> tuple[float, float] | None:
        if config.distribution_type != "normal":
            return None
        params = config.distribution_params
        if "mean" not in params or "var" not in params:
            return None
        mean, var = float(params["mean"]), float(params["var"])
        if var <= 0:
            return None
        return mean, var
