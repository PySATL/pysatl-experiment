"""Warmup, bounded calibration, and streaming measurement repeats."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from pysatl_experiment.exception.measurement_error import MeasurementError
from pysatl_experiment.persistence.models.time_complexity_result import TimeComplexityResult
from pysatl_experiment.persistence.models.time_complexity_result_key import TimeComplexityResultKey
from pysatl_experiment.service.abstract_statistic_timer import AbstractStatisticTimer
from pysatl_experiment.types.configuration.measurement_config import MeasurementConfig
from pysatl_experiment.types.measurement.statistic_measurement_work import StatisticMeasurementWork


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory


class StatisticMeasurementProcessor:
    """Create a fresh criterion for each sample/spec and reuse it for its repeats."""

    def __init__(
        self, factory: AbstractCriterionFactory, timer: AbstractStatisticTimer, config: MeasurementConfig
    ) -> None:
        self._factory = factory
        self._timer = timer
        self._config = config

    def process(self, work: StatisticMeasurementWork) -> Iterator[TimeComplexityResult]:
        """Yield only requested repeats; warmup and calibration are not persisted."""
        criterion = self._factory.create(work.criterion_spec)
        for _ in range(self._config.warmup_calls):
            criterion.execute_statistic(work.sample.sample)
        calls = 1
        if self._config.mode == "calibrated_loop":
            if self._config.target_block_duration_ms is None:
                raise ValueError("Calibrated loops require a target duration")
            target = self._config.target_block_duration_ms * 1_000_000
            for _ in range(self._config.calibration_max_attempts):
                elapsed = self._timer.measure(criterion, work.sample.sample, calls)
                if elapsed >= target:
                    break
                if calls >= self._config.calibration_max_calls:
                    raise MeasurementError("Calibration reached its call limit before the target duration")
                calls = min(self._config.calibration_max_calls, max(calls + 1, calls * 2))
            else:
                raise MeasurementError("Calibration reached its attempt limit before the target duration")
        for repeat in work.repeats:
            elapsed = self._timer.measure(criterion, work.sample.sample, calls)
            key = TimeComplexityResultKey(
                work.sample.key, work.criterion_spec.criterion_id, work.measurement_id, work.process_run, repeat
            )
            yield TimeComplexityResult(key, elapsed_ns=elapsed, calls_count=calls)
