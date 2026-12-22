"""Fit a Bahadur curve from durable observations."""

from typing_extensions import override

from pysatl_experiment.persistence.abstract_efficiency_result_dao import AbstractEfficiencyResultDAO
from pysatl_experiment.persistence.abstract_p_value_dao import AbstractPValueDAO
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.efficiency.bahadur_estimator import BahadurEstimator
from pysatl_experiment.types.planning.bahadur_task import BahadurTask
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


class BahadurCalculationStep(AbstractExperimentStep):
    """Fit once per exact criterion and grid, independent of the power pipeline."""

    def __init__(
        self,
        source: AbstractPValueDAO,
        results: AbstractEfficiencyResultDAO,
        estimator: BahadurEstimator,
        execution_id: int | None,
    ) -> None:
        self._source, self._results, self._estimator = source, results, estimator
        self._execution_id = execution_id

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Read exact counts and persist a self-contained estimate."""
        if not isinstance(task, BahadurTask) or self._execution_id is None:
            raise TypeError("Bahadur calculation requires a task and an execution ID")
        if self._results.read(task.experiment_name, task.result_id) is not None:
            return
        points = []
        for selector in task.points:
            point = self._source.read(task.experiment_name, selector.point_id)
            if point is None or (point.sample_size, point.samples_count, point.tail) != (
                selector.sample_size,
                selector.samples_count,
                selector.tail,
            ):
                raise ValueError(f"Missing or incompatible p-value at n={selector.sample_size}")
            points.append(point)
        try:
            estimate = self._estimator.estimate(tuple(points))
        except (ValueError, ArithmeticError) as error:
            raise ValueError(f"{task.scenario_name}/{task.points[0].criterion.criterion_code}: {error}") from error
        self._results.write_batch(task.experiment_name, self._execution_id, {task.result_id: estimate})
