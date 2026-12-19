"""Expose the reusable operation as an independently pluggable step."""

from typing_extensions import override

from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.critical_value.critical_value_calculation_service import CriticalValueCalculationService
from pysatl_experiment.types.planning.critical_value_task import CriticalValueTask
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


class CriticalValueCalculationStep(CriticalValueCalculationService, AbstractExperimentStep):
    """Adapt a typed operation to the generic experiment executor."""

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Validate the assignment and delegate to the reusable operation."""
        if not isinstance(task, CriticalValueTask):
            raise TypeError("CriticalValueCalculationStep requires CriticalValueTask")
        super().execute(task)
