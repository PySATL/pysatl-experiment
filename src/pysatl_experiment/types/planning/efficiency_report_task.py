"""Work assigned to the efficiency report step."""

from dataclasses import dataclass

from pysatl_experiment.types.configuration.report_config import ReportConfig
from pysatl_experiment.types.planning.bahadur_task import BahadurTask
from pysatl_experiment.types.planning.efficiency_task import EfficiencyTask
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class EfficiencyReportTask(ExperimentTask):
    """Select the estimates and publication settings for one report."""

    experiment_name: str
    report: ReportConfig
    estimates: tuple[EfficiencyTask | BahadurTask, ...]
