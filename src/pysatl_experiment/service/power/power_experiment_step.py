"""Execute one experiment calculation using reusable internal operations."""

from typing_extensions import override

from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.power.power_calculation_service import PowerCalculationService
from pysatl_experiment.service.power.power_calibration_service import PowerCalibrationService
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.power_task import PowerTask


class PowerExperimentStep(AbstractExperimentStep):
    """Delegate criterion work within a single computation stage."""

    def __init__(
        self,
        calibrations: PowerCalibrationService,
        calculation: PowerCalculationService,
    ) -> None:
        """Compose independently reusable calculation operations."""
        self._calibrations = calibrations
        self._calculation = calculation

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Run the planned work and retain completed results."""
        if not isinstance(task, PowerTask):
            raise TypeError("PowerExperimentStep requires PowerTask")
        self._calibrations.execute(task)
        self._calculation.execute(task)
