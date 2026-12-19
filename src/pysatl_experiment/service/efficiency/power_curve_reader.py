"""Read a curve from the exact power aggregates identified by a plan."""

from pysatl_experiment.persistence.abstract_experiment_execution_reader import AbstractExperimentExecutionReader
from pysatl_experiment.persistence.models.experiment_execution import ExperimentExecution
from pysatl_experiment.service.power.power_result_reader import PowerResultReader
from pysatl_experiment.types.efficiency.efficiency_curve import EfficiencyCurve
from pysatl_experiment.types.efficiency.power_point import PowerPoint


class PowerCurveReader:
    """Reject incomplete sources and changes to the source during reads."""

    def __init__(self, history: AbstractExperimentExecutionReader, results: PowerResultReader) -> None:
        self._history, self._results = history, results

    def source(self, name: str) -> ExperimentExecution:
        """Require the most recent attempt to have completed successfully as power."""
        execution = self._history.latest(name)
        if execution is None or execution.experiment_type != "power" or execution.status != "succeeded":
            raise ValueError(
                f"Source power experiment {name!r} must have a successful latest execution in this database"
            )
        return execution

    def read(self, curve: EfficiencyCurve) -> tuple[PowerPoint, ...]:
        """Return one complete curve and verify that its source stayed current."""
        name = curve.series[0].samples.experiment_name
        if name is None:
            raise ValueError("Power curve requires a source experiment name")
        self._check_execution(name, curve.source_execution_id)
        points = []
        for series in curve.series:
            _, result = self._results.read_result(series, curve.alpha)
            points.append(
                PowerPoint(
                    series.calibration.sample_size, result.result_id, result.samples_count, result.rejected_count
                )
            )
        self._check_execution(name, curve.source_execution_id)
        return tuple(points)

    def _check_execution(self, name: str, execution_id: int) -> None:
        if self.source(name).execution_id != execution_id:
            raise ValueError(f"Source power experiment {name!r} changed during efficiency calculation; retry the run")
