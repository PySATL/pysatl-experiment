"""Sequential execution of arbitrary registered experiment steps."""

import logging
from collections.abc import Mapping

from typing_extensions import override

from pysatl_experiment.configuration.models.step_status import StepStatus
from pysatl_experiment.service.abstract_experiment_executor import AbstractExperimentExecutor
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan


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
        missing = {item.step_id for item in plan.items if item.step_id not in steps}
        if missing:
            raise ValueError(f"Unregistered experiment steps: {sorted(missing)}")
        self.step_statuses = dict.fromkeys((item.step_id for item in plan.items), StepStatus.PENDING)
        for item in plan.items:
            self.step_statuses[item.step_id] = StepStatus.RUNNING
            logger.info("Experiment step started", extra={"step": item.step_id})
            try:
                steps[item.step_id].execute(item.task)
            except Exception:
                self.step_statuses[item.step_id] = StepStatus.FAILED
                logger.exception("Experiment step failed", extra={"step": item.step_id})
                raise
            self.step_statuses[item.step_id] = StepStatus.DONE
            logger.info("Experiment step finished", extra={"step": item.step_id})
