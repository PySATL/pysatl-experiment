"""Contract for asymptotic efficiency exponents from distribution parameters."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.configuration.distribution_config import DistributionConfig


class AbstractAnalyticExponent(ABC):
    """Provide an analytic reference for the asymptotic error exponent.

    A provider may give the optimal exponent for a pair of distributions.
    The criterion used to estimate power may have a lower limiting rate.

    Implementations declare which distribution families they support, so the
    calculation step can chain several providers and use the first one that
    recognizes the configured pair.
    """

    @abstractmethod
    def supports(self, hypothesis: DistributionConfig, alternative: DistributionConfig) -> bool:
        """Return whether this provider can evaluate the given pair."""

    @abstractmethod
    def exponent(self, hypothesis: DistributionConfig, alternative: DistributionConfig) -> float:
        """Return the asymptotic exponent for the supported pair.

        Raises
        ------
        ValueError
            If the parameters are outside the supported family.
        OverflowError
            If the analytic reference exceeds the finite float range.
        """
