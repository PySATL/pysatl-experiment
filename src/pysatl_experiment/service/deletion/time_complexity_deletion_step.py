"""Execute explicit timing-result and sample cleanup scopes."""

from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.abstract_time_complexity_result_dao import AbstractTimeComplexityResultDAO
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.deletion.time_complexity_deletion_facade import TimeComplexityDeletionFacade
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.time_complexity_deletion_task import TimeComplexityDeletionTask


class TimeComplexityDeletionStep(AbstractExperimentStep):
    """Delete results before samples; each DAO owns its own transaction."""

    def __init__(self, samples: AbstractGeneratedSampleDAO, results: AbstractTimeComplexityResultDAO) -> None:
        self._facade = TimeComplexityDeletionFacade(samples, results)

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Delete only explicitly assigned data without calculating a new scope."""
        if not isinstance(task, TimeComplexityDeletionTask):
            raise TypeError("Deletion step requires TimeComplexityDeletionTask")
        self._facade.delete(task)
