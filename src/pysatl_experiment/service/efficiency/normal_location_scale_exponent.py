"""Analytic Hodges-Lehmann exponent for the normal location-scale family."""

import math

from typing_extensions import override

from pysatl_experiment.service.abstract_analytic_exponent import AbstractAnalyticExponent
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig


class NormalLocationScaleExponent(AbstractAnalyticExponent):
    """Compute the Kullback-Leibler rate for normal hypothesis and alternative.

    For a consistent test the asymptotic Hodges-Lehmann exponent equals the
    Kullback-Leibler divergence ``KL(F_alternative || F_hypothesis)``. This
    is a limit value; the numeric estimate is finite-sample and is not
    expected to match it exactly.
    """

    @override
    def supports(self, hypothesis: DistributionConfig, alternative: DistributionConfig) -> bool:
        """Support pairs of normal distributions with named mean and variance."""
        return self._family_parameters(hypothesis) is not None and self._family_parameters(alternative) is not None

    @override
    def exponent(self, hypothesis: DistributionConfig, alternative: DistributionConfig) -> float:
        """Return ``KL(F_alternative || F_hypothesis)`` for normal families.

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
        """
        null = self._family_parameters(hypothesis)
        other = self._family_parameters(alternative)
        if null is None or other is None:
            raise ValueError("Normal location-scale exponent requires normal hypothesis and alternative")
        mean_0, var_0 = null
        mean_1, var_1 = other
        return math.log(math.sqrt(var_0 / var_1)) + (var_1 + (mean_1 - mean_0) ** 2) / (2.0 * var_0) - 0.5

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
