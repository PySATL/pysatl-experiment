"""Delete power experiment progress while preserving the shared calibration catalog."""

from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.abstract_power_result_dao import AbstractPowerResultDAO
from pysatl_experiment.persistence.queries.generated_sample_delete_scope import GeneratedSampleDeleteScope
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.power_deletion_task import PowerDeletionTask


class PowerDeletionStep(AbstractExperimentStep):
    """Make scoped cleanup repeatable even after an interrupted overwrite."""

    def __init__(
        self,
        samples: AbstractGeneratedSampleDAO,
        results: AbstractPowerResultDAO,
    ) -> None:
        self._samples, self._results = samples, results

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Delete derived power state before generated observations."""
        if not isinstance(task, PowerDeletionTask):
            raise TypeError("Power cleanup requires PowerDeletionTask")
        query = GeneratedSampleQuery(experiment_name=task.experiment_name)
        self._results.delete(task.experiment_name)
        self._samples.delete(GeneratedSampleDeleteScope(query))
