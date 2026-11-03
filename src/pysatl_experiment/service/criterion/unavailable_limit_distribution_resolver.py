"""Prevent implicit simulation when an experiment has already supplied its source."""

from pysatl_criterion.hypothesis_testing.limit_distribution.base import AbstractLimitDistributionResolver
from pysatl_criterion.statistics.goodness_of_fit.goodness_of_fit_statistic import AbstractGoodnessOfFitStatistic
from typing_extensions import override


class UnavailableLimitDistributionResolver(AbstractLimitDistributionResolver):
    """Report absence instead of replacing a concurrently removed prepared source."""

    @override
    def resolve(self, statistic: AbstractGoodnessOfFitStatistic, sample_size: int) -> list[float] | None:
        """Return absence so the decision chain reports a missing distribution."""
        return None
