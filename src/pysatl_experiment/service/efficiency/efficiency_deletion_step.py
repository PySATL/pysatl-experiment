"""Remove efficiency checkpoints as part of an overwrite plan."""

from typing_extensions import override

from pysatl_experiment.persistence.abstract_efficiency_result_dao import AbstractEfficiencyResultDAO
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.planning.efficiency_deletion_task import EfficiencyDeletionTask
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


class EfficiencyDeletionStep(AbstractExperimentStep):
    """Clear saved estimates independently of power data and run history."""

    def __init__(self, results: AbstractEfficiencyResultDAO) -> None:
        self._results = results

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Clear the checkpoints named by the plan."""
        if not isinstance(task, EfficiencyDeletionTask):
            raise TypeError("Efficiency deletion requires EfficiencyDeletionTask")
        self._results.delete(task.experiment_name)
