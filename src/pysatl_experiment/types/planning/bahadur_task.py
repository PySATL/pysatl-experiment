"""Selectors for a Bahadur fit and its report."""

from dataclasses import dataclass

from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.p_value_task import PValueTask


@dataclass(frozen=True)
class BahadurTask(ExperimentTask):
    """Collect ordered input selectors for a single criterion."""

    experiment_name: str
    result_id: str
    scenario_name: str
    points: tuple[PValueTask, ...]
