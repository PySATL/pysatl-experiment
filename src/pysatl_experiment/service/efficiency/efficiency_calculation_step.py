"""Execute one registered estimation strategy and checkpoint its result."""

from collections.abc import Mapping

from typing_extensions import override

from pysatl_experiment.persistence.abstract_efficiency_result_dao import AbstractEfficiencyResultDAO
from pysatl_experiment.service.abstract_efficiency_estimator import AbstractEfficiencyEstimator
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.efficiency.power_curve_reader import PowerCurveReader
from pysatl_experiment.types.planning.efficiency_task import EfficiencyTask
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


class EfficiencyCalculationStep(AbstractExperimentStep):
    """Compute one curve per assignment and save it as a bounded checkpoint."""

    def __init__(
        self,
        source: PowerCurveReader,
        results: AbstractEfficiencyResultDAO,
        strategies: Mapping[tuple[str, str], AbstractEfficiencyEstimator],
    ) -> None:
        self._source, self._results, self._strategies = source, results, dict(strategies)

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Reuse a saved estimate or run the configured fit."""
        if not isinstance(task, EfficiencyTask):
            raise TypeError("Efficiency calculation requires EfficiencyTask")
        if self._results.read(task.experiment_name, task.curve.result_id) is not None:
            return
        points = self._source.read(task.curve)
        try:
            estimate = self._strategies[task.strategy].estimate(points, task.min_power)
        except ValueError as error:
            series = task.curve.series[0]
            raise ValueError(
                f"{series.scenario_name}/{series.criterion_spec.criterion_code}, alpha={task.curve.alpha}: {error}"
            ) from error
        self._results.write_batch(
            task.experiment_name, task.curve.source_execution_id, {task.curve.result_id: estimate}
        )
