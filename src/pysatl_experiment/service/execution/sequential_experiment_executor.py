"""Sequential execution of arbitrary registered experiment steps."""

from collections.abc import Mapping

from typing_extensions import override

from pysatl_experiment.service.abstract_experiment_executor import AbstractExperimentExecutor
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan


class SequentialExperimentExecutor(AbstractExperimentExecutor):
    """Check all registrations before any step can change data."""

    @override
    def execute(self, plan: ExperimentPlan, steps: Mapping[str, AbstractExperimentStep]) -> None:
        """Respect plan order, including repeated uses of the same step."""
        missing = {item.step_id for item in plan.items if item.step_id not in steps}
        if missing:
            raise ValueError(f"Unregistered experiment steps: {sorted(missing)}")
        for item in plan.items:
            steps[item.step_id].execute(item.task)
