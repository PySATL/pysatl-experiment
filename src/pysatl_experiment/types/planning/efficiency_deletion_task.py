"""Scope of an efficiency overwrite."""

from dataclasses import dataclass

from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class EfficiencyDeletionTask(ExperimentTask):
    """Remove estimates owned by the named efficiency experiment."""

    experiment_name: str
