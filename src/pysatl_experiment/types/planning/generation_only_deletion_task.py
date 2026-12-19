"""Scope of a generation-only overwrite."""

from dataclasses import dataclass

from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class GenerationOnlyDeletionTask(ExperimentTask):
    """Remove labelled samples owned by the named generation-only experiment."""

    experiment_name: str
