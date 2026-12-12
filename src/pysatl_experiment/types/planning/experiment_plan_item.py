"""Association between a step and its assignment."""

from dataclasses import dataclass

from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class ExperimentPlanItem:
    """Select a registered step and provide its task."""

    step_id: str
    task: ExperimentTask
