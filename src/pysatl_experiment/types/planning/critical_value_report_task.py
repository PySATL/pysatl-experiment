"""Render a selected PDF template using this run's calculated bounds."""

from dataclasses import dataclass
from decimal import Decimal

from pysatl_experiment.types.configuration.report_config import ReportConfig
from pysatl_experiment.types.critical_value.critical_value_series import CriticalValueSeries
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class CriticalValueReportTask(ExperimentTask):
    """Keep template selection independent of shared-catalog state."""

    experiment_name: str
    report: ReportConfig
    series: tuple[CriticalValueSeries, ...]
    significance_levels: tuple[Decimal, ...]
