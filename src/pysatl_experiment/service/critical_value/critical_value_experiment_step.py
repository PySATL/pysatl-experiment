"""Execute one experiment calculation using reusable internal operations."""

from typing_extensions import override

from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.critical_value.critical_value_calculation_service import CriticalValueCalculationService
from pysatl_experiment.types.planning.critical_value_task import CriticalValueTask
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


class CriticalValueExperimentStep(AbstractExperimentStep):
    """Delegate criterion work within a single computation stage."""

    def __init__(
        self,
        calculation: CriticalValueCalculationService,
    ) -> None:
        """Compose independently reusable calculation operations."""
        self._calculation = calculation

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Run the planned work and retain completed results."""
        if not isinstance(task, CriticalValueTask):
            raise TypeError("CriticalValueExperimentStep requires CriticalValueTask")
        self._calculation.execute(task)
