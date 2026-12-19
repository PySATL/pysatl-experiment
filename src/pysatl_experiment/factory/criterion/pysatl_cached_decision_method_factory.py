"""Compose native library services and decision methods for persisted calibrations."""

from functools import partial

from pysatl_criterion.hypothesis_testing.distribution_service import DistributionService
from pysatl_criterion.hypothesis_testing.goodness_of_fit_test.goodness_of_fit_test import CriticalValueDecisionMethod
from pysatl_criterion.hypothesis_testing.limit_distribution import (
    AbstractLimitDistributionResolver,
    CompositeLimitDistributionResolver,
    MonteCarloLimitDistributionResolver,
    StorageLimitDistributionResolver,
)
from pysatl_criterion.persistence.sqlalchemy.database import AlchemyDatabase
from pysatl_criterion.persistence.sqlalchemy.unit_of_work import AlchemyUnitOfWork

from pysatl_experiment.persistence.pysatl.bounded_calibration_reader import BoundedCalibrationReader


class PysatlCachedDecisionMethodFactory:
    """Bind native components without IO during assembly or changing library defaults."""

    def __init__(self, database: AlchemyDatabase) -> None:
        self._database = database

    def create_service(
        self,
        monte_carlo_count: int = 10_000,
        *,
        max_statistics: int = 100_000,
        minimum_statistics: int = 1,
        resolver: AbstractLimitDistributionResolver | None = None,
    ) -> DistributionService:
        """Supply a native service with bounded storage-first source selection."""
        if (
            isinstance(monte_carlo_count, bool)
            or not isinstance(monte_carlo_count, int)
            or not (0 < minimum_statistics <= monte_carlo_count <= max_statistics)
        ):
            raise ValueError("Invalid Monte Carlo count or source limits")
        reader = BoundedCalibrationReader(self._database, max_statistics, minimum_statistics=minimum_statistics)
        fallback = resolver if resolver is not None else MonteCarloLimitDistributionResolver(monte_carlo_count)
        sources = CompositeLimitDistributionResolver([StorageLimitDistributionResolver(reader), fallback])
        return DistributionService(
            partial(AlchemyUnitOfWork, self._database.session_factory),
            resolver=sources,
            minimum_statistics=minimum_statistics,
            max_statistics=max_statistics,
        )

    def create(
        self,
        monte_carlo_count: int = 10_000,
        *,
        max_statistics: int = 100_000,
        minimum_statistics: int = 1,
        resolver: AbstractLimitDistributionResolver | None = None,
    ) -> CriticalValueDecisionMethod:
        """Return the library decision method using the same persistent acquisition service."""
        return CriticalValueDecisionMethod(
            provider=self.create_service(
                monte_carlo_count,
                max_statistics=max_statistics,
                minimum_statistics=minimum_statistics,
                resolver=resolver,
            )
        )
