"""Explicit assignments for power experiment steps."""

from dataclasses import dataclass

from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class PowerDeletionTask(ExperimentTask):
    """Describe bounded work without embedding datasets or services."""

    experiment_name: str
