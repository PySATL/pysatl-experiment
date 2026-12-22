"""Contract for asymptotic efficiency exponents from distribution parameters."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.configuration.distribution_config import DistributionConfig


class AbstractAnalyticExponent(ABC):
    """Provide the asymptotic error exponent of a consistent test analytically.

    The numeric efficiency estimator is finite-sample; the analytic exponent
    is its large-sample limit. Exposing both lets reports judge how close the
    fitted slope is to the theoretical value.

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
        """
