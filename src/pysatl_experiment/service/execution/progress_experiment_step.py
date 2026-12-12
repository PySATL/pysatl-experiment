"""Decorate a step with caller-owned execution notifications."""

from collections.abc import Callable

from typing_extensions import override

from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


class ProgressExperimentStep(AbstractExperimentStep):
    """Notify before execution and after successful completion only."""

    def __init__(
        self,
        step: AbstractExperimentStep,
        step_id: str,
        before: Callable[[str], None],
        after: Callable[[], None],
    ) -> None:
        self._step, self._step_id = step, step_id
        self._before, self._after = before, after

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Preserve the wrapped task and propagate its error unchanged."""
        self._before(self._step_id)
        self._step.execute(task)
        self._after()
