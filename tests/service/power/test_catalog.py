"""Native service caching with duplicate-preserving quantiles and bounded payload reads."""

import json
from decimal import Decimal
from functools import partial
from pathlib import Path

import pytest
from pysatl_criterion.hypothesis_testing.distribution_service import DistributionService
from pysatl_criterion.persistence.models.distribution_key import DistributionKey
from pysatl_criterion.persistence.models.limit_distribution import LimitDistributionModel
from pysatl_criterion.persistence.queries.critical_value import CriticalValueLookupQuery
from pysatl_criterion.persistence.sqlalchemy.database import AlchemyDatabase
from pysatl_criterion.persistence.sqlalchemy.models.limit_distribution import LimitDistributionORM
from pysatl_criterion.persistence.sqlalchemy.storage import CriticalValueStorage, DistributionStorage
from pysatl_criterion.persistence.sqlalchemy.unit_of_work import AlchemyUnitOfWork
from pysatl_criterion.statistics.alternative import AlternativeType
from sqlalchemy import update

from pysatl_experiment.types.critical_value import AlternativeDirection, CalibrationIdentity


@pytest.mark.parametrize(
    ("tail", "alpha", "lower", "upper"),
    [
        ("left", "0.75", 0.25, None),
        ("right", "0.25", None, 0.25),
        ("two_tailed", "0.5", 0.0, 0.25),
    ],
)
def test_catalog_calculates_and_caches_weighted_quantiles(
    tmp_path: Path, tail: AlternativeDirection, alpha: str, lower: float | None, upper: float | None
) -> None:
    database = AlchemyDatabase(f"sqlite:///{tmp_path / 'catalog.sqlite'}")
    try:
        database.init()
        identity = CalibrationIdentity("CUSTOM", (), '{"statistic_version": 1}', 8, tail)
        model = LimitDistributionModel(
            "CUSTOM", {}, 8, 4, [0.0, 0.0, 0.0, 1.0], criterion_configuration=json.loads(identity.configuration_json)
        )
        assert DistributionStorage(database).insert(model)
        key = DistributionKey("CUSTOM", {}, 8, json.loads(identity.configuration_json))
        service = DistributionService(partial(AlchemyUnitOfWork, database.session_factory))
        result = service.get_critical_value(
            key, Decimal(alpha), AlternativeType(tail), minimum_statistics=4, max_statistics=4
        )
        assert result.monte_carlo_count == 4
        assert result.lower_value == lower and result.upper_value == upper
        key = DistributionKey("CUSTOM", {}, 8, json.loads(identity.configuration_json))
        cached = CriticalValueStorage(database).get(
            CriticalValueLookupQuery(key, 4, Decimal(alpha), AlternativeType(tail))
        )
        assert cached is not None and cached.lower_value == lower and cached.upper_value == upper
        assert (
            service.get_critical_value(
                key, Decimal(alpha), AlternativeType(tail), minimum_statistics=4, max_statistics=4
            )
            == result
        )
        # Filtering must happen before reading/decoding even a corrupt oversized payload.
        with database.engine.begin() as connection:
            connection.execute(update(LimitDistributionORM).values(monte_carlo_count=5))
            connection.exec_driver_sql("UPDATE limit_distributions SET results_statistics = X'00'")
        with pytest.raises(ValueError, match="outside configured"):
            service.get_critical_value(
                key, Decimal(alpha), AlternativeType(tail), minimum_statistics=1, max_statistics=4
            )
    finally:
        database.dispose()
