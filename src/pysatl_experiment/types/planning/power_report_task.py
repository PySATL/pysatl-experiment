"""Explicit assignments for power experiment steps."""

from dataclasses import dataclass
from decimal import Decimal

from pysatl_experiment.types.configuration.report_config import ReportConfig
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.power.power_series import PowerSeries


@dataclass(frozen=True)
class PowerReportTask(ExperimentTask):
    """Describe bounded work without embedding datasets or services."""

    experiment_name: str
    report: ReportConfig
    seed: int
    series: tuple[PowerSeries, ...]
    significance_levels: tuple[Decimal, ...]
