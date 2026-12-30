"""Bind every requested aggregate, including reused checkpoints, to one run."""

from collections.abc import Iterator

from typing_extensions import override

from pysatl_experiment.persistence.abstract_power_execution_result_dao import AbstractPowerExecutionResultDAO
from pysatl_experiment.persistence.models.power_execution_result import PowerExecutionResult
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.power.power_result_reader import PowerResultReader
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.power_task import PowerTask


class PowerResultBindingStep(AbstractExperimentStep):
    """Publish a complete set of references before rendering reports."""

    def __init__(
        self, reader: PowerResultReader, bindings: AbstractPowerExecutionResultDAO, execution_id: int | None
    ) -> None:
        self._reader, self._bindings, self._execution_id = reader, bindings, execution_id

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Skip standalone plan execution without a history record."""
        if not isinstance(task, PowerTask):
            raise TypeError("Power result binding requires PowerTask")
        if self._execution_id is not None:
            self._bindings.write(self._references(task, self._execution_id), batch_size=task.write_batch_size)

    def _references(self, task: PowerTask, execution_id: int) -> Iterator[PowerExecutionResult]:
        for series in task.series:
            for alpha in task.significance_levels:
                calibration, result = self._reader.read_result(series, alpha)
                yield PowerExecutionResult(execution_id, series, alpha, calibration.calibration_id, result.result_id)
