"""Calculate rejection proportions using bounded statistic reads and fixed critical areas."""

from __future__ import annotations

from collections.abc import Sequence
from math import sqrt
from typing import TYPE_CHECKING

import numpy as np
from numba import jit
from numpy.typing import NDArray

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.abstract_power_result_dao import AbstractPowerResultDAO
from pysatl_experiment.persistence.models.power_calibration import PowerCalibration
from pysatl_experiment.persistence.models.power_result import PowerResult
from pysatl_experiment.service.batch.writer.db_batch_item_writer import DbBatchItemWriter
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.abstract_progress_scope import AbstractProgressScope
from pysatl_experiment.service.progress.batch_progress_observer import BatchProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.service.statistics.criterion_statistic_processor import CriterionStatisticProcessor
from pysatl_experiment.service.statistics.generated_sample_reader import GeneratedSampleReader
from pysatl_experiment.types.planning.power_task import PowerTask
from pysatl_experiment.types.power.power_series import PowerSeries


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_batch_runner_factory import AbstractBatchRunnerFactory
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory


class PowerCalculationService:
    """Checkpoint one compact aggregate per exact source range and calibration."""

    def __init__(
        self,
        samples: AbstractGeneratedSampleDAO,
        criteria: AbstractCriterionFactory,
        results: AbstractPowerResultDAO,
        runners: AbstractBatchRunnerFactory,
        *,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._samples, self._criteria, self._results = samples, criteria, results
        self._runners = runners

    @staticmethod
    def rejects(value: float, calibration: PowerCalibration) -> bool:
        """Reject strictly outside the bounds; equality belongs to the acceptance region."""
        return (calibration.lower is not None and value < calibration.lower) or (
            calibration.upper is not None and value > calibration.upper
        )

    @staticmethod
    @jit(nopython=True, cache=True)
    def _count_rejections(values: NDArray[np.float64], lower: float | None, upper: float | None) -> int:
        rejected = 0
        for value in values:
            if (lower is not None and value < lower) or (upper is not None and value > upper):
                rejected += 1
        return rejected

    @staticmethod
    def _count_batch_rejections(values: Sequence[float], calibration: PowerCalibration) -> int:
        lower, upper = calibration.lower, calibration.upper
        # Avoid array conversion and JIT dispatch for tiny checkpoint tails.
        if len(values) <= 8:
            rejected = 0
            for value in values:
                if (lower is not None and value < lower) or (upper is not None and value > upper):
                    rejected += 1
            return rejected
        return PowerCalculationService._count_rejections(np.asarray(values, dtype=np.float64), lower, upper)

    @staticmethod
    def wilson(rejected: int, total: int) -> tuple[float, float]:
        """Return a conditional 95 percent Wilson interval for a binomial proportion."""
        if total <= 0 or not 0 <= rejected <= total:
            raise ValueError("Invalid binomial counts")
        z = 1.959963984540054
        p = rejected / total
        denominator = 1 + z * z / total
        center = (p + z * z / (2 * total)) / denominator
        radius = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
        return max(0.0, center - radius), min(1.0, center + radius)

    def execute(self, task: PowerTask) -> None:
        """Reuse complete aggregates and save each newly calculated result."""
        if not isinstance(task, PowerTask):
            raise TypeError("Power calculation requires PowerTask")
        for series in task.series:
            for alpha in task.significance_levels:
                experiment = series.samples.experiment_name
                calibration = self._results.read_calibration(
                    experiment, PowerCalibration.key_for(series.calibration, alpha)
                )
                if calibration is None:
                    raise ValueError("No frozen calibration is available")
                key = PowerResult.key_for(series, calibration)
                result = self._results.read(experiment, key)
                if result is None:
                    start, stop = series.samples.sample_index_start, series.samples.sample_index_stop
                    if start is None or stop is None:
                        raise ValueError("Power calculation requires bounded sample indices")
                    with self._progress.open(
                        f"Power {series.criterion_spec.criterion_code} alpha={alpha}",
                        total=stop - start,
                        unit="samples",
                    ) as scope:
                        result = self._calculate(series, calibration, task, key, scope)
                        if result is None:
                            continue
                        scope.phase("Saving aggregate")
                        self._results.write_batch([result])
                        scope.persisted(result.samples_count)

    def _calculate(
        self,
        series: PowerSeries,
        calibration: PowerCalibration,
        task: PowerTask,
        key: str,
        scope: AbstractProgressScope,
    ) -> PowerResult | None:
        samples = series.samples
        if samples.sample_index_start is None or samples.sample_index_stop is None:
            raise ValueError("Power calculation requires bounded sample indices")
        total = rejected = 0
        reader = GeneratedSampleReader(self._samples, samples, task.read_batch_size)

        def accumulate(values: Sequence[float]) -> None:
            nonlocal total, rejected
            total += len(values)
            rejected += self._count_batch_rejections(values, calibration)

        with self._runners.create(
            write_batch_size=task.write_batch_size,
            parallel_workers=task.parallel_workers,
            failure_policy=task.failure_policy,
            failure_threshold=task.failure_threshold,
        ) as runner:
            runner.run(
                reader,
                DbBatchItemWriter(accumulate),
                processor=CriterionStatisticProcessor(self._criteria, series.criterion_spec),
                observer=BatchProgressObserver(scope),
            )
        # An incomplete aggregate would block reuse of this immutable result key.
        if total != samples.sample_index_stop - samples.sample_index_start:
            return None
        return PowerResult(samples.experiment_name, key, total, rejected)
