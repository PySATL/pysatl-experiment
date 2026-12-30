"""Remove generation_only checkpoints as part of an overwrite plan."""

from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.queries.generated_sample_delete_scope import GeneratedSampleDeleteScope
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.generation_only_deletion_task import GenerationOnlyDeletionTask


class GenerationOnlyDeletionStep(AbstractExperimentStep):
    """Clear labelled samples independently of other experiments and run history."""

    def __init__(self, results: AbstractGeneratedSampleDAO) -> None:
        self._results = results

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Clear the checkpoints named by the plan."""
        if not isinstance(task, GenerationOnlyDeletionTask):
            raise TypeError("GenerationOnly deletion requires GenerationOnlyDeletionTask")
        query = GeneratedSampleQuery(experiment_name=task.experiment_name, labelled_only=True)
        self._results.delete(GeneratedSampleDeleteScope(query))
