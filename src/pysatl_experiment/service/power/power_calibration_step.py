"""Expose the reusable operation as an independently pluggable step."""

from typing_extensions import override

from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.power.power_calibration_service import PowerCalibrationService
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.power_task import PowerTask


class PowerCalibrationStep(PowerCalibrationService, AbstractExperimentStep):
    """Adapt a typed operation to the generic experiment executor."""

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Validate the assignment and delegate to the reusable operation."""
        if not isinstance(task, PowerTask):
            raise TypeError("PowerCalibrationStep requires PowerTask")
        super().execute(task)
