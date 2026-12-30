"""Read report estimates from exact persisted power work identities."""

from collections.abc import Iterator
from decimal import Decimal

from pysatl_experiment.persistence.abstract_power_result_dao import AbstractPowerResultDAO
from pysatl_experiment.persistence.models.power_calibration import PowerCalibration
from pysatl_experiment.persistence.models.power_execution_result import PowerExecutionResult
from pysatl_experiment.persistence.models.power_result import PowerResult
from pysatl_experiment.service.power.power_calculation_service import PowerCalculationService
from pysatl_experiment.types.planning.power_report_task import PowerReportTask
from pysatl_experiment.types.power.power_estimate import PowerEstimate
from pysatl_experiment.types.power.power_series import PowerSeries


class PowerResultReader:
    """Reconstruct estimates from frozen calibrations and durable binomial counts."""

    def __init__(self, results: AbstractPowerResultDAO) -> None:
        self._results = results

    def iterate(self, task: PowerReportTask) -> Iterator[PowerEstimate]:
        """Read one aggregate at a time, rejecting missing or mismatched work."""
        for series in task.series:
            samples = series.samples
            if samples.experiment_name != task.experiment_name:
                raise ValueError("Report series belongs to another experiment")
            for alpha in task.significance_levels:
                calibration, result = self.read_result(series, alpha)
                lower, upper = PowerCalculationService.wilson(result.rejected_count, result.samples_count)
                yield PowerEstimate(
                    series, calibration, result, result.rejected_count / result.samples_count, lower, upper
                )

    def read_result(
        self, series: PowerSeries, alpha: Decimal, *, binding: PowerExecutionResult | None = None
    ) -> tuple[PowerCalibration, PowerResult]:
        """Load and validate one exact aggregate and its frozen calibration."""
        samples = series.samples
        if samples.experiment_name is None:
            raise ValueError("Power result requires an experiment name")
        label = f"{series.scenario_name}/{series.criterion_spec.criterion_code}, n={samples.sample_size}, alpha={alpha}"
        calibration = self._results.read_calibration(
            samples.experiment_name, PowerCalibration.key_for(series.calibration, alpha)
        )
        if calibration is None:
            raise ValueError(f"Missing saved power calibration for {label}")
        result_id = PowerResult.key_for(series, calibration)
        if binding is not None:
            if binding.calibration_id != calibration.calibration_id or binding.result_id != result_id:
                raise ValueError(f"Inconsistent saved power binding for {label}")
            result_id = binding.result_id
        result = self._results.read(samples.experiment_name, result_id)
        if result is None:
            raise ValueError(f"Missing saved power result for {label}")
        if (
            samples.sample_index_start is None
            or samples.sample_index_stop is None
            or result.samples_count != samples.sample_index_stop - samples.sample_index_start
        ):
            raise ValueError(f"Power result does not match the requested statistic range for {label}")
        return calibration, result
