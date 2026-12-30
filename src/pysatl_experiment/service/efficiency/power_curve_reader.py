"""Read a curve from the exact power aggregates identified by a plan."""

from decimal import Decimal

from pysatl_experiment.persistence.abstract_experiment_execution_reader import AbstractExperimentExecutionReader
from pysatl_experiment.persistence.abstract_power_execution_result_dao import AbstractPowerExecutionResultDAO
from pysatl_experiment.persistence.models.experiment_execution import ExperimentExecution
from pysatl_experiment.persistence.models.power_execution_result import PowerExecutionResult
from pysatl_experiment.service.power.power_result_reader import PowerResultReader
from pysatl_experiment.types.efficiency.efficiency_curve import EfficiencyCurve
from pysatl_experiment.types.efficiency.power_point import PowerPoint


class PowerCurveReader:
    """Reject incomplete sources and changes to the source during reads."""

    def __init__(
        self,
        history: AbstractExperimentExecutionReader,
        results: PowerResultReader,
        bindings: AbstractPowerExecutionResultDAO,
    ) -> None:
        self._history, self._results = history, results
        self._bindings = bindings

    def source(self, name: str) -> ExperimentExecution:
        """Select the newest successful power run even after a later failed attempt."""
        execution = self._history.latest(name, successful_only=True)
        if execution is None or execution.experiment_type != "power" or execution.status != "succeeded":
            raise ValueError(f"Source power experiment {name!r} must have a successful execution in this database")
        return execution

    def bindings(
        self, execution: ExperimentExecution, scenario: str, alpha: Decimal
    ) -> tuple[PowerExecutionResult, ...]:
        """Read references without resolving the current environment's generators."""
        rows = tuple(self._bindings.iterate(execution.experiment_name, execution.execution_id, scenario, alpha))
        if not rows:
            raise ValueError(
                f"Power execution {execution.execution_id} has no result bindings for {scenario}, alpha={alpha}. "
                "Run power again with reuse or overwrite."
            )
        return rows

    def read(self, curve: EfficiencyCurve) -> tuple[PowerPoint, ...]:
        """Return one complete curve and verify that its source stayed current."""
        if not curve.bindings:
            raise ValueError("Power curve requires execution bindings")
        name = curve.bindings[0].series.samples.experiment_name
        self._check_execution(name, curve.source_execution_id)
        points = []
        for binding in curve.bindings:
            series = binding.series
            if (
                binding.execution_id != curve.source_execution_id
                or binding.significance_level != curve.alpha
                or series.samples.experiment_name != name
            ):
                raise ValueError("Power binding does not match the selected execution")
            _, result = self._results.read_result(series, curve.alpha, binding=binding)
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
