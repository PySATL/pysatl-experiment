"""Clean experiment progress without deleting shared catalog calibrations."""

from typing_extensions import override

from pysatl_experiment.persistence.abstract_critical_value_reference_dao import AbstractCriticalValueReferenceDAO
from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.queries.generated_sample_delete_scope import GeneratedSampleDeleteScope
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.planning.critical_value_deletion_task import CriticalValueDeletionTask
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


class CriticalValueDeletionStep(AbstractExperimentStep):
    """Delete local result references and generated samples through persistence."""

    def __init__(
        self,
        samples: AbstractGeneratedSampleDAO,
        results: AbstractCriticalValueReferenceDAO,
    ) -> None:
        self._samples = samples
        self._results = results

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Restrict overwrite to the explicit experiment scope."""
        if not isinstance(task, CriticalValueDeletionTask):
            raise TypeError("Critical-value cleanup requires CriticalValueDeletionTask")
        query = GeneratedSampleQuery(experiment_name=task.experiment_name)
        self._results.delete(task.experiment_name)
        self._samples.delete(GeneratedSampleDeleteScope(query))
