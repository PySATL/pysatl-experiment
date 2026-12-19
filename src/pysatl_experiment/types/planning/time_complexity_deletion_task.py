"""Explicit cleanup work for a time complexity experiment."""

from dataclasses import dataclass

from pysatl_experiment.persistence.queries.generated_sample_delete_scope import GeneratedSampleDeleteScope
from pysatl_experiment.persistence.queries.time_complexity_result_delete_scope import TimeComplexityResultDeleteScope
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class TimeComplexityDeletionTask(ExperimentTask):
    """Delete selected results before selected samples through their DAOs."""

    results: TimeComplexityResultDeleteScope
    samples: GeneratedSampleDeleteScope
