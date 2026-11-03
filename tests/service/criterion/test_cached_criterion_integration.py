"""Real library criterion, Monte Carlo, persistence, and guarded bound caching."""

from decimal import Decimal
from pathlib import Path
from unittest.mock import create_autospec

import numpy as np
import pytest
from pysatl_criterion.hypothesis_testing.distribution_service import DistributionService
from pysatl_criterion.hypothesis_testing.goodness_of_fit_test.goodness_of_fit_test import GoodnessOfFitTest
from pysatl_criterion.hypothesis_testing.limit_distribution.base import (
    AbstractLimitDistributionResolver,
    MonteCarloLimitDistributionResolver,
)
from pysatl_criterion.persistence.models.critical_value import CriticalValueModel
from pysatl_criterion.persistence.models.distribution_key import DistributionKey
from pysatl_criterion.persistence.models.limit_distribution import LimitDistributionModel
from pysatl_criterion.persistence.queries.critical_value import CriticalValueLookupQuery
from pysatl_criterion.persistence.sqlalchemy.database import AlchemyDatabase
from pysatl_criterion.persistence.sqlalchemy.models.limit_distribution import LimitDistributionORM
from pysatl_criterion.persistence.sqlalchemy.storage import CriticalValueStorage, DistributionStorage
from pysatl_criterion.statistics.alternative import AlternativeType
from pysatl_criterion.statistics.goodness_of_fit.goodness_of_fit_statistic import AbstractGoodnessOfFitStatistic
from sqlalchemy import update
from sqlalchemy.exc import OperationalError

from pysatl_experiment.factory.criterion import PysatlCachedDecisionMethodFactory, PysatlCriterionFactory
from pysatl_experiment.types import Sample
from pysatl_experiment.types.configuration import CriterionConfig


@pytest.fixture
def native() -> AbstractGoodnessOfFitStatistic:
    factory = PysatlCriterionFactory()
    return factory.create_native(factory.resolve("normal", CriterionConfig(criterion_code="SW")))


@pytest.fixture
def sample() -> Sample:
    return Sample(np.array([-1.2, -0.8, -0.4, -0.1, 0.2, 0.5, 0.9, 1.4], dtype=np.float64))


def test_monte_carlo_then_persist_then_cache_survives_new_instances(
    tmp_path: Path, native: AbstractGoodnessOfFitStatistic, sample: Sample, monkeypatch: pytest.MonkeyPatch
) -> None:
    simulations = 0
    calculations = 0
    original_resolve = MonteCarloLimitDistributionResolver.resolve
    original_calculate = DistributionService._calculate

    def simulate(
        self: MonteCarloLimitDistributionResolver, statistic: AbstractGoodnessOfFitStatistic, sample_size: int
    ) -> list[float]:
        nonlocal simulations
        simulations += 1
        return original_resolve(self, statistic, sample_size)

    def calculate(
        distribution: LimitDistributionModel, level: Decimal, alternative: AlternativeType
    ) -> CriticalValueModel:
        nonlocal calculations
        calculations += 1
        return original_calculate(distribution, level, alternative)

    monkeypatch.setattr(MonteCarloLimitDistributionResolver, "resolve", simulate)
    monkeypatch.setattr(DistributionService, "_calculate", staticmethod(calculate))
    connection = f"sqlite:///{tmp_path / 'cache.sqlite'}"
    key = DistributionKey.from_statistic(native, sample.size)
    database = AlchemyDatabase(connection)
    try:
        database.init()
        method = PysatlCachedDecisionMethodFactory(database).create(12, max_statistics=16)
        test = GoodnessOfFitTest(native)
        first = test.test(sample.values.tolist(), 0.05, method)
        assert simulations == calculations == 1
        stored = DistributionStorage(database).get(key)
        assert stored is not None and stored.monte_carlo_count == 12
        cached = CriticalValueStorage(database).get(
            CriticalValueLookupQuery(key, 12, Decimal("0.05"), AlternativeType.LEFT)
        )
        assert cached is not None and first.critical_value == cached.lower_value
        assert test.test(sample.values.tolist(), 0.05, method) == first
        assert simulations == calculations == 1
        test.test(sample.values.tolist(), 0.1, method)
        assert simulations == 1 and calculations == 2
    finally:
        database.dispose()
    reopened = AlchemyDatabase(connection)
    try:
        reopened.init()
        method = PysatlCachedDecisionMethodFactory(reopened).create(12, max_statistics=16)
        assert GoodnessOfFitTest(native).test(sample.values.tolist(), 0.05, method) == first
        assert simulations == 1 and calculations == 2
    finally:
        reopened.dispose()


def test_prepared_statistics_are_persisted_and_ties_keep_their_frequency(
    tmp_path: Path, native: AbstractGoodnessOfFitStatistic, sample: Sample
) -> None:
    source = create_autospec(AbstractLimitDistributionResolver, instance=True)
    source.resolve.return_value = [0.0, 0.0, 0.0, 1.0]
    database = AlchemyDatabase(f"sqlite:///{tmp_path / 'cache.sqlite'}")
    try:
        database.init()
        method = PysatlCachedDecisionMethodFactory(database).create(4, resolver=source)
        test = GoodnessOfFitTest(native)
        result = test.test(sample.values.tolist(), 0.75, method)
        assert result.critical_value == 0.25
        test.test(sample.values.tolist(), 0.5, method)
        source.resolve.assert_called_once_with(native, sample.size)
    finally:
        database.dispose()


def test_storage_failure_does_not_trigger_monte_carlo(
    tmp_path: Path, native: AbstractGoodnessOfFitStatistic, sample: Sample
) -> None:
    source = create_autospec(AbstractLimitDistributionResolver, instance=True)
    database = AlchemyDatabase(f"sqlite:///{tmp_path / 'uninitialized.sqlite'}")
    try:
        method = PysatlCachedDecisionMethodFactory(database).create(4, resolver=source)
        with pytest.raises(OperationalError):
            GoodnessOfFitTest(native).test(sample.values.tolist(), 0.05, method)
        source.resolve.assert_not_called()
    finally:
        database.dispose()


def test_oversized_existing_source_is_rejected_before_payload_decoding(
    tmp_path: Path, native: AbstractGoodnessOfFitStatistic, sample: Sample
) -> None:
    source = create_autospec(AbstractLimitDistributionResolver, instance=True)
    database = AlchemyDatabase(f"sqlite:///{tmp_path / 'oversized.sqlite'}")
    try:
        database.init()
        model = LimitDistributionModel.from_statistic(native, sample.size, [0.0] * 8)
        DistributionStorage(database).insert(model)
        with database.engine.begin() as session:
            session.execute(update(LimitDistributionORM).values(monte_carlo_count=9))
            session.exec_driver_sql("UPDATE limit_distributions SET results_statistics = X'00'")
        method = PysatlCachedDecisionMethodFactory(database).create(4, max_statistics=8, resolver=source)
        with pytest.raises(ValueError, match="outside configured"):
            GoodnessOfFitTest(native).test(sample.values.tolist(), 0.05, method)
        source.resolve.assert_not_called()
    finally:
        database.dispose()


@pytest.mark.parametrize(("count", "maximum"), [(0, 8), (-1, 8), (True, 8), (9, 8), (4, 0)])
def test_invalid_limits_fail_without_connecting(tmp_path: Path, count: int, maximum: int) -> None:
    path = tmp_path / "not-created.sqlite"
    database = AlchemyDatabase(f"sqlite:///{path}")
    try:
        with pytest.raises(ValueError):
            PysatlCachedDecisionMethodFactory(database).create(count, max_statistics=maximum)
        assert not path.exists()
    finally:
        database.dispose()
