"""Coordinate scoped cleanup shared by overwrite and permanent deletion."""

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.abstract_time_complexity_result_dao import AbstractTimeComplexityResultDAO
from pysatl_experiment.types.planning.time_complexity_deletion_task import TimeComplexityDeletionTask


class TimeComplexityDeletionFacade:
    """Delete timing results before their sample payloads through storage contracts."""

    def __init__(self, samples: AbstractGeneratedSampleDAO, results: AbstractTimeComplexityResultDAO) -> None:
        self._samples = samples
        self._results = results

    def delete(self, task: TimeComplexityDeletionTask) -> None:
        """Apply the assigned scopes, stopping before samples if result deletion fails."""
        self._results.delete(task.results)
        self._samples.delete(task.samples)
