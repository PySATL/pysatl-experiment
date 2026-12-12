"""Sequential report work for a selected template."""

from dataclasses import dataclass

from pysatl_experiment.types.configuration.measurement_config import MeasurementConfig
from pysatl_experiment.types.configuration.report_config import ReportConfig
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.time_complexity_report_series import TimeComplexityReportSeries


@dataclass(frozen=True)
class TimeComplexityReportTask(ExperimentTask):
    """Read configured result series in batches and produce one report.

    The report step must limit sessions and repeats to the supplied measurement
    protocol and verify completeness before producing a report.
    """

    experiment_name: str
    report: ReportConfig
    series: tuple[TimeComplexityReportSeries, ...]
    measurement: MeasurementConfig
    read_batch_size: int
