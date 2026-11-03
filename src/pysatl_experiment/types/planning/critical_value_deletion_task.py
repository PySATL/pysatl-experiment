"""Cleanup of experiment-local results, statistics, and generated samples."""

from dataclasses import dataclass

from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class CriticalValueDeletionTask(ExperimentTask):
    """Never request deletion from the shared library calibration catalog."""

    experiment_name: str
