"""Observe assignment progress without changing plan execution rules."""

from collections.abc import Mapping

from typing_extensions import override

from pysatl_experiment.service.abstract_experiment_executor import AbstractExperimentExecutor
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.execution.progress_experiment_step import ProgressExperimentStep
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan


class ProgressExperimentExecutor(AbstractExperimentExecutor):
    """Notify completed assignments through a replaceable progress observer.

    The wrapped executor retains preflight validation and ordering. Assignments
    advance only after successful execution; presentation belongs to the observer.
    """

    def __init__(
        self, executor: AbstractExperimentExecutor, *, observer: AbstractProgressObserver | None = None
    ) -> None:
        self._executor = executor
        self._observer = observer if observer is not None else NullProgressObserver()

    @override
    def execute(self, plan: ExperimentPlan, steps: Mapping[str, AbstractExperimentStep]) -> None:
        """Observe assignments while the wrapped executor retains validation and order."""
        with self._observer.open("Experiment", total=len(plan.items), unit="tasks") as scope:
            wrapped = {
                key: ProgressExperimentStep(step, key, scope.phase, scope.advance) for key, step in steps.items()
            }
            self._executor.execute(plan, wrapped)
