"""Sequential execution of arbitrary registered experiment steps."""

import logging
from collections.abc import Mapping

from typing_extensions import override

from pysatl_experiment.parallel.task_outcomes import TaskOutcomes, current_step
from pysatl_experiment.service.abstract_experiment_executor import AbstractExperimentExecutor
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan
from pysatl_experiment.types.step_status import StepStatus


logger = logging.getLogger(__name__)


class SequentialExperimentExecutor(AbstractExperimentExecutor):
    """Check all registrations before any step can change data.

    Every plan item transitions through the step lifecycle
    (``pending`` -> ``running`` -> ``done``/``failed``); transitions are
    recorded in ``step_statuses`` and emitted as structured log records with
    the ``step`` context field, so incomplete runs leave an auditable trace.
    """

    def __init__(self) -> None:
        self.step_statuses: dict[str, StepStatus] = {}

    @override
    def execute(self, plan: ExperimentPlan, steps: Mapping[str, AbstractExperimentStep]) -> None:
        """Respect plan order, including repeated uses of the same step."""
        self.step_statuses.clear()
        missing = {item.step_id for item in plan.items if item.step_id not in steps}
        if missing:
            raise ValueError(f"Unregistered experiment steps: {sorted(missing)}")
        self.step_statuses = dict.fromkeys((item.step_id for item in plan.items), StepStatus.PENDING)
        for position, item in enumerate(plan.items):
            if plan.on_step:
                plan.on_step(position, item.step_id, StepStatus.PENDING, 0, 0)
        for position, item in enumerate(plan.items):
            outcomes = TaskOutcomes()
            self.step_statuses[item.step_id] = StepStatus.RUNNING
            if plan.on_step:
                plan.on_step(position, item.step_id, StepStatus.RUNNING, 0, 0)
            logger.info("Experiment step started", extra={"step": item.step_id})
            token = current_step.set(outcomes)
            try:
                steps[item.step_id].execute(item.task)
            except BaseException:
                self.step_statuses[item.step_id] = StepStatus.FAILED
                logger.exception("Experiment step failed", extra={"step": item.step_id})
                raise
            else:
                self.step_statuses[item.step_id] = StepStatus.DONE
                logger.info("Experiment step finished", extra={"step": item.step_id})
            finally:
                current_step.reset(token)
                if plan.on_step:
                    plan.on_step(
                        position, item.step_id, self.step_statuses[item.step_id], outcomes.total, outcomes.failed
                    )
