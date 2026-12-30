"""Reusable generation work independent of an experiment family."""

from dataclasses import dataclass, field

from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


@dataclass(frozen=True)
class GenerationTask(ExperimentTask):
    """Generate an exact half-open index interval using a resolved specification."""

    samples: GeneratedSampleQuery
    generator_spec: ResolvedGeneratorSpec
    seed: int
    write_batch_size: int = 1000
    parallel_workers: int = 1
    failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST
    failure_threshold: float = 0.01
    purpose: str = field(default="", kw_only=True)

    def __post_init__(self) -> None:
        """Require exact selection and valid generation execution settings."""
        if not isinstance(self.failure_policy, TaskFailurePolicy) or not 0 <= self.failure_threshold <= 1:
            raise ValueError("Invalid generation failure settings")
        if self.samples.series_id is None or self.samples.sample_size is None:
            raise ValueError("Generation requires an exact series_id and sample_size")
        if self.samples.sample_index_start is None or self.samples.sample_index_stop is None:
            raise ValueError("Generation requires a bounded sample-index range")
        for name, minimum in (("seed", 0), ("write_batch_size", 1), ("parallel_workers", 1)):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
