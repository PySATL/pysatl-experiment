"""Read report estimates from exact persisted power work identities."""

from collections.abc import Iterator

from pysatl_experiment.persistence.abstract_power_result_dao import AbstractPowerResultDAO
from pysatl_experiment.persistence.models.power_calibration import PowerCalibration
from pysatl_experiment.persistence.models.power_result import PowerResult
from pysatl_experiment.service.power.power_calculation_service import PowerCalculationService
from pysatl_experiment.types.planning.power_report_task import PowerReportTask
from pysatl_experiment.types.power.power_estimate import PowerEstimate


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
                calibration = self._results.read_calibration(
                    task.experiment_name, PowerCalibration.key_for(series.calibration, alpha)
                )
                if calibration is None:
                    raise ValueError("Missing saved power calibration")
                result = self._results.read(task.experiment_name, PowerResult.key_for(series, calibration))
                if result is None:
                    raise ValueError("Missing saved power result")
                if (
                    samples.sample_index_start is None
                    or samples.sample_index_stop is None
                    or (result.samples_count != samples.sample_index_stop - samples.sample_index_start)
                ):
                    raise ValueError("Power result does not match the requested statistic range")
                lower, upper = PowerCalculationService.wilson(result.rejected_count, result.samples_count)
                yield PowerEstimate(
                    series, calibration, result, result.rejected_count / result.samples_count, lower, upper
                )
