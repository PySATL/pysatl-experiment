"""Expose native bounded distribution reads through the library reader contract."""

from functools import partial

from pysatl_criterion.hypothesis_testing.distribution_service import DistributionService
from pysatl_criterion.persistence.models.distribution_key import DistributionKey
from pysatl_criterion.persistence.models.limit_distribution import LimitDistributionModel
from pysatl_criterion.persistence.sqlalchemy.database import AlchemyDatabase
from pysatl_criterion.persistence.sqlalchemy.unit_of_work import AlchemyUnitOfWork
from pysatl_criterion.persistence.stores.base import IStoreReader
from typing_extensions import override


class BoundedCalibrationReader(IStoreReader[LimitDistributionModel, DistributionKey]):
    """Delegate source limits and payload validation entirely to the library service."""

    def __init__(
        self, database: AlchemyDatabase, max_statistics: int = 100_000, *, minimum_statistics: int = 1
    ) -> None:
        self._service = DistributionService(
            partial(AlchemyUnitOfWork, database.session_factory),
            minimum_statistics=minimum_statistics,
            max_statistics=max_statistics,
        )

    @override
    def get(self, query: DistributionKey) -> LimitDistributionModel | None:
        """Return None only for absence; invalid or oversized stored sources remain errors."""
        return self._service.read_distribution(query)
