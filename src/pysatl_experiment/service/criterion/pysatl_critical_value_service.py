"""Delegate prepared-source calculation and historical result reads to pysatl-criterion."""

from __future__ import annotations

import json
from decimal import Decimal
from functools import partial
from typing import TYPE_CHECKING

from pysatl_criterion.hypothesis_testing.distribution_service import DistributionService
from pysatl_criterion.persistence.models.distribution_key import DistributionKey
from pysatl_criterion.persistence.sqlalchemy.database import AlchemyDatabase
from pysatl_criterion.persistence.sqlalchemy.unit_of_work import AlchemyUnitOfWork
from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.service.abstract_critical_value_service import AbstractCriticalValueService
from pysatl_experiment.service.criterion.prepared_statistic_distribution_resolver import (
    PreparedStatisticDistributionResolver,
)
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.service.statistics.criterion_statistic_processor import CriterionStatisticProcessor
from pysatl_experiment.types.critical_value.critical_value_estimate import CriticalValueEstimate
from pysatl_experiment.types.critical_value.critical_value_series import CriticalValueSeries
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_batch_runner_factory import AbstractBatchRunnerFactory
    from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory


class PysatlCriticalValueService(AbstractCriticalValueService):
    """Map framework assignments to public library APIs without reimplementing their work."""

    def __init__(
        self,
        database: AlchemyDatabase,
        criteria: PysatlCriterionFactory,
        samples: AbstractGeneratedSampleDAO,
        runners: AbstractBatchRunnerFactory,
        *,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        self._runners = runners
        self._progress = progress if progress is not None else NullProgressObserver()
        self._database, self._criteria, self._samples = database, criteria, samples
        self._uow = partial(AlchemyUnitOfWork, database.session_factory)

    @staticmethod
    def _key(series: CriticalValueSeries) -> DistributionKey:
        identity = series.calibration
        return DistributionKey(
            identity.criterion_code,
            dict(identity.parameters),
            identity.sample_size,
            json.loads(identity.configuration_json),
        )

    @override
    def calculate(
        self,
        series: CriticalValueSeries,
        levels: tuple[Decimal, ...],
        *,
        read_batch_size: int,
        maximum: int,
        write_batch_size: int = 100,
        parallel_workers: int = 1,
        failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST,
        failure_threshold: float = 0.01,
    ) -> str:
        """Let the library persist the selected source, calculate all levels, and archive bounds."""
        native = self._criteria.create_native(series.criterion_spec)
        size = series.calibration.sample_size
        if (
            DistributionKey.from_statistic(native, size) != self._key(series)
            or native.alternative().type().value != series.calibration.alternative
        ):
            raise ValueError("Criterion does not match its calibration identity")
        resolver = PreparedStatisticDistributionResolver(
            self._samples,
            series.samples,
            read_batch_size,
            maximum,
            self._runners,
            write_batch_size=write_batch_size,
            parallel_workers=parallel_workers,
            failure_policy=failure_policy,
            failure_threshold=failure_threshold,
            processor=CriterionStatisticProcessor(self._criteria, series.criterion_spec),
            progress=self._progress,
        )
        service = DistributionService(self._uow, max_statistics=maximum)
        result = self._database.run(
            lambda: service.resolve_critical_values(native, size, levels, resolver=resolver), write=True
        )
        return result.result_id

    @override
    def read(self, calculation_id: str, series: CriticalValueSeries, level: Decimal) -> CriticalValueEstimate:
        """Read immutable archived bounds; never consult or repair the mutable live catalog."""
        result = self._database.run(lambda: DistributionService(self._uow).get_result(calculation_id))
        if result is None:
            raise ValueError("Missing saved library critical-value calculation")
        for bound in result.critical_values:
            if bound.significance_level == level:
                if (
                    bound.distribution_key != self._key(series)
                    or bound.alternative_type.value != series.calibration.alternative
                ):
                    raise ValueError("Saved library calculation does not match report identity")
                return CriticalValueEstimate(
                    series,
                    bound.monte_carlo_count,
                    level,
                    bound.lower_value,
                    bound.upper_value,
                    result.source_id,
                    result.result_id,
                    result.method,
                )
        raise ValueError("Saved library calculation does not contain the requested significance level")
